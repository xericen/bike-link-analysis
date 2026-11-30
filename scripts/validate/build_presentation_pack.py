"""Build a presentation evidence pack from verified existing reports; no new analysis scores."""
import json,hashlib
from datetime import datetime,timezone
from pathlib import Path
from backend.research import conclusion
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/"docs/presentation-ready-20261126"
NAMES={"seoul":"서울","daejeon":"대전","sejong":"세종"}
def digest(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def representative(packet):
    """Original score rank1, including failed routing; never pick only successes."""
    c=packet["cities"][0]
    s=next(x for x in c["candidates"] if x["rank"]==1)
    route=s["route"];connected=route["status"]=="model_connected"
    months=s["monthly_ranks"]
    assert s["top10_months"]==sum(r["rank"] is not None and r["rank"]<=10 for r in months)
    return {"city":c["city"],"period_start":c["period_start"],"period_end":c["period_end"],
       "site_id":s["site_id"],"rank":s["rank"],"district":s["district"],
       "latitude":s["latitude"],"longitude":s["longitude"],"nearby_rentals_1000m":s["nearby_rentals_1000m"],
       "facilities_within_500m":s["facilities_within_500m"],"nearest_existing_station_m":s["nearest_station_distance_m"],
       "anchor_name":route["anchor_name"],"anchor_distance_m":route["straight_to_anchor_m"],
       "added_area_km2":s["potential_added_area_m2"]/1e6,
       "top10_months":s["top10_months"],"eligible_months":s["eligible_months"],
       "route_status":route["status"],"before_minutes":route.get("before_minutes") if connected else None,
       "after_minutes":route.get("after_minutes") if connected else None,
       "model_gain_minutes":route.get("improvement_minutes") if connected else None,
       "assumed_pickup_return_seconds":route.get("assumed_pickup_return_seconds"),
       "route_reference_dates":s.get("route_data_dates",[]),"action":s["action"],"unchecked":s["unchecked"],
       "claim_type":"observed_proxy + algorithm + spatial/route model; no installation effect",
       "candidate":s}
def write(name,text):
    p=OUT/name
    if p.exists():raise FileExistsError(p)
    p.parent.mkdir(parents=True,exist_ok=True);p.write_text(text)
def run():
    source=ROOT/"docs/conclusion-20261123/results.json";before=digest(source)
    rows=[];manifest={"built_at":datetime.now(timezone.utc).isoformat(),"selection_rule":"각 도시 개별 전체기간 기본점수1위. 성공한 경로만 선택하지 않음.","sources":{}}
    for city in NAMES:
        packet=conclusion.read(city,"individual")
        row=representative(packet);rows.append(row)
        write(city+"-source.json",json.dumps(packet,ensure_ascii=False,indent=2,allow_nan=False))
        for p in (source,ROOT/"data/individual"/city/"sources.json",ROOT/"data/reference/individual_scopes.json"):
            manifest["sources"][str(p.relative_to(ROOT))]=digest(p)
    assert before==digest(source)
    write("candidates.json",json.dumps(rows,ensure_ascii=False,indent=2,allow_nan=False))
    md=["# 대표 후보3곳 증빙표","",
        "각 도시의 개별 전체기간 기본점수1위, 총3곳이다. 도시별 관측기간이 다르므로 수치의 도시 간 우열 비교에 사용하지 않는다. 격자 ID는 기존 대여소 ID가 아니다.",
        "선정된 후보가 현장·허가 검증을 통과했다는 뜻은 아니다. 경로 미확인도 그대로 포함한다.","",
        "|도시·기간|후보·위치|선정 근거|공간 모델|연결 경로|검토할 조치|","|---|---|---|---|---|---|"]
    for r in rows:
        route="연결 미확인·판단 보류" if r["route_status"]!="model_connected" else f"현재 도로망 기본 모델 {r['before_minutes']:.2f}→{r['after_minutes']:.2f}분, 차이 {r['model_gain_minutes']:.2f}분"
        md.append(f"|{NAMES[r['city']]} {r['period_start']}~{r['period_end']}|{r['site_id']} · {r['district']} · {r['latitude']:.6f},{r['longitude']:.6f}|주변1km 관측대여 {r['nearby_rentals_1000m']:,}건·시설500m {r['facilities_within_500m']}개·월TOP10 {r['top10_months']}/{r['eligible_months']}|개별 추가면적 {r['added_area_km2']:.6f}km²|{route}|{'현장 통행·부지 확인 후 검토' if r['route_status']=='model_connected' else '경로 접속부터 재확인'}|")
    md += ["","주변 대여량은 기존 대여소의 합계이며 새 후보에서 발생할 수요의 예측이 아니다. 후보끼리 주변 대여소가 겹칠 수 있어 합산하지 않는다.",
       "추가면적은 한 후보 주변300m를 가정한 값이며 실제 신규 접근 인구·이용량·환승 효과가 아니다. 여러 후보 선택 시에는 별도 합집합 계산을 사용한다.",
       "연결 경로는 현재 OSM 도로망 모델이다. 기본 대여·반납 가정, 경로조회 시점, 후속 대안 경로를 혼합하지 않는다.",""]
    for r in rows:
        md += [f"## {NAMES[r['city']]} — {r['site_id']}",
          f"- 앵커: {r['anchor_name']}까지 직선 {r['anchor_distance_m']:.1f}m. 최근접 기존 대여소 {r['nearest_existing_station_m']:.1f}m와는 다른 거리다.",
          f"- 기본 경로 대여·반납 가정: {r['assumed_pickup_return_seconds']}초. 경로 조회 기준일: {', '.join(r['route_reference_dates']) or '원본 route 참조'}.",
          f"- 현 화면 검토 의견: {r['action']}",
          "- 추가 확인: "+" / ".join(r["unchecked"]),
          f"- [해당 도시 실제 응답 스냅샷]({r['city']}-source.json) · [원본 결론](../conclusion-20261123/results.json)",""]
    write("01_CANDIDATE_EVIDENCE.md","\n".join(md))
    manifest["artifacts"]={p.name:digest(p) for p in OUT.glob("*.json")}
    manifest["operational_update"]=False
    write("manifest.json",json.dumps(manifest,ensure_ascii=False,indent=2))
    print(json.dumps({"candidates":len(rows),"source_unchanged":before==digest(source)}))
if __name__=="__main__":run()

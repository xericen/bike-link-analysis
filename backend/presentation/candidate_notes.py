"""Presentation-only notes from prepared planning data and exact-period route evidence."""
import math
from datetime import date
from fastapi import HTTPException
def number(value,suffix=""):
    if not isinstance(value,(int,float)) or isinstance(value,bool) or not math.isfinite(value):return "미확보"
    return format(value,",.0f")+suffix

def note(row,route_candidate=None):
    route=route_candidate.get("route",{}) if route_candidate else {}
    status=route.get("status")
    label="경로 모델 확인" if status=="model_connected" else "경로 추가 확인" if status else "현재 기간의 경로 자료 미연결"
    return {"site_id":row["site_id"],"reason":"기존 대여소와 "+number(row.get("nearest_station_distance_m"),"m")+" 떨어진 곳으로, 주변 1km 대여 "+number(row.get("nearby_rentals_1000m"),"건")+"과 공공시설 500m 내 "+number(row.get("facilities_within_500m"),"개")+"를 함께 고려했습니다.",
      "space_label":"공간 조건으로 선정","route_label":label,"route_status":status or "evidence_unlinked",
      "route_note":"현재 OSM 도로망의 모델 경로이며 실제 통행·설치 검증이 아닙니다." if status=="model_connected" else "현재 화면 조건으로 연결 가능한 경로인지 추가 확인해야 합니다.",
      "field_label":"현장·허가 미확인","source_route_dates":(route_candidate or {}).get("route_data_dates",[]),
      "period_safe":True}
def matching_route(row,packets,city,start,end):
    for c in packets:
        if c.get("city")!=city or c.get("period_start")!=start or c.get("period_end")!=end:continue
        for s in c.get("candidates",[]):
            if s.get("site_id")==row.get("site_id") and all(isinstance(s.get(k),(int,float)) and isinstance(row.get(k),(int,float)) and abs(s[k]-row[k])<1e-7 for k in ("latitude","longitude")):return s
    return None
def read(city,start,end):
    if city not in ("all","seoul","daejeon","sejong"):raise HTTPException(404,"지원하지 않는 도시입니다.")
    try:
        if date.fromisoformat(start)>date.fromisoformat(end):raise ValueError()
    except (ValueError,TypeError):raise HTTPException(422,"분석 시작일·종료일을 확인하세요.")
    from backend.presentation import individual
    individual_mode=city!="all" and individual.matches(city,start,end)
    if individual_mode:plan=individual.read(city,"planning",{"date_start":start,"date_end":end})
    else:
        from backend.services.planning import prepared
        plan=prepared(city,start,end)
    plans=plan.get("cities") if city=="all" else [plan]
    rows=[]
    for p in plans or []:
        c=p.get("city") or city
        if (p.get("date_start"),p.get("date_end"))!=(start,end):raise HTTPException(409,"후보 근거와 선택 기간이 다릅니다.")
        packets=[]
        if individual_mode:
            from backend.research.conclusion_runtime import presentation
            try:packets=presentation().read(c,"individual")["cities"]
            except HTTPException:pass # Unlinked evidence is explicit; never substitute another period.
        rows.append({"city":c,"period_start":start,"period_end":end,
             "candidates":[note(s,matching_route(s,packets,c,start,end)) for s in p.get("new_sites",[])[:10]]})
    return {"available":bool(plan.get("available")),"cities":rows,"period_start":start,"period_end":end,
            "note":"경로 미연결은 통행 불가능이라는 뜻이 아닙니다. 공간 선정·경로 모델·현장 허가를 구분합니다.","operational_update":False}

def highlight(groups):
    """One example from existing top lists; not a new ranking or stock inference."""
    for morning in groups:
        if morning.get("window")!="morning":continue
        for row in morning.get("top",[]):
            for evening in groups:
                if evening.get("window")!="evening" or evening.get("direction")==morning.get("direction"):continue
                match=next((x for x in evening.get("top",[]) if x["station_id"]==row["station_id"]),None)
                if match:
                    text=f"{row['station_name']}({row['station_id']})은 오전 {row['same_direction_days']}/{row['observed_days']}일 {morning['direction']}, 오후 {match['same_direction_days']}/{match['observed_days']}일 {evening['direction']}였습니다."
                    if row.get("observed_months",0)>1:text+=f" 오전은 {row['same_direction_months']}/{row['observed_months']}개월 같은 방향이었습니다."
                    return {"station_id":row["station_id"],"text":text,"kind":"observed_reversal"}
    for group in groups:
        if group.get("top"):
            row=group["top"][0];window="오전" if group["window"]=="morning" else "오후"
            text=f"{row['station_name']}({row['station_id']})은 {window} {row['same_direction_days']}/{row['observed_days']}일 {group['direction']}였습니다."
            if row.get("observed_months",0)>1:text+=f" {row['same_direction_months']}/{row['observed_months']}개월 같은 방향이었습니다."
            return {"station_id":row["station_id"],"text":text,"kind":"observed_direction"}
    return None

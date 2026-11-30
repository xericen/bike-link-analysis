"""Reproducible read-only checks for outstanding evidence. Does not write analysis DBs."""
import argparse, csv, hashlib, json, sqlite3
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.neighbors import BallTree
from backend.presentation.individual import scope
from backend.research.evidence_intake import validate_record

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/"docs/verification-20261124"
def save(name,value):
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/name).write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False))
def sources():
    p=ROOT/"data/raw/visibility-20261123/seoul-timetable-20250930.csv"
    f=pd.read_csv(p,dtype=str,encoding="utf-8-sig")
    rows=[]
    for line,g in f.groupby("LINE",dropna=False):
        rows.append({"line":str(line),"rows":len(g),"missing_weekday":int(g.WEEKTAG.isna().sum()),
                     "weekday_values":sorted(g.WEEKTAG.dropna().unique().tolist())})
    return {"checked_at":"2026-11-24","raw_rows":len(f),"sha256":hashlib.file_digest(p.open("rb"),"sha256").hexdigest(),
      "missing_weekday_rows":int(f.WEEKTAG.isna().sum()),"lines":rows,
      "december_effective_verified":False,"weekday_imputation_performed":False,
      "sources":[
        {"name":"서울 공식 시간표","url":"https://data.seoul.go.kr/dataList/OA-22522/L/1/datasetView.do",
         "finding":"공개 목록의 파일은250930.csv. 12월 시행 이력은 제공 내용에서 확인되지 않음."},
        {"name":"세종 BRT 공식 정류장 현황","url":"https://www.data.go.kr/data/15118026/fileData.do",
         "finding":"정류장 순번·좌표 자료. 정류장별 과거 도착 시각 증거로 사용할 수 없음."},
        {"name":"세종 공식 출발 시간표","url":"https://www.sctc.kr/www/conts/view.do?mnucd=140",
         "finding":"기존 확보2025-10-24 시행 출발표 재사용. 중간 정류장 시각 자료가 아니므로 보간하지 않음."}],
      "note":"공개 기준일을 시행일로 간주하거나 요일 누락을 평일로 채우지 않았습니다."}
def opening_checks():
    source=ROOT/"docs/visibility-20261123/opening-events.json"
    report=json.loads(source.read_text())
    station=pd.read_csv(ROOT/"data/individual/seoul/stations.csv").dropna(subset=["latitude","longitude"]).reset_index(drop=True)
    tree=BallTree(np.radians(station[["latitude","longitude"]].to_numpy(float)),metric="haversine")
    events=report["all_events"]
    neighborhoods={}
    for e in events:
        for sid in (e["station_id"],e["control_station_id"]):
            if sid in neighborhoods:continue
            row=station[station.station_id==sid]
            if len(row)!=1:raise ValueError("Station key ambiguous")
            ix=tree.query_radius(np.radians(row[["latitude","longitude"]].to_numpy(float)),r=1000/6371000)[0]
            neighborhoods[sid]=station.iloc[ix].station_id.astype(str).tolist()
    db=ROOT/"data/individual/seoul/analysis.sqlite"
    with sqlite3.connect(db.resolve().as_uri()+"?mode=ro",uri=True) as con:
        f=pd.read_sql_query("SELECT station_id,date,SUM(rental_count) rentals FROM station_usage WHERE region_id='seoul' GROUP BY station_id,date",con)
    pivot=f.pivot(index="date",columns="station_id",values="rentals").fillna(0)
    pivot.index=pd.to_datetime(pivot.index)
    out=[]
    for e in events:
        def series(sid):
            return pivot[[s for s in neighborhoods[sid] if s in pivot]].sum(axis=1)
        diff=series(e["station_id"])-series(e["control_station_id"])
        event=pd.Timestamp(e["event_date"])
        before=diff.loc[event-pd.Timedelta(days=28):event-pd.Timedelta(days=1)].to_numpy(float)
        after=diff.loc[event:event+pd.Timedelta(days=27)].to_numpy(float)
        if len(before)!=28 or len(after)!=28:raise ValueError("Incomplete window")
        weekly=[float(v.mean()) for v in np.split(before,4)]
        placebo=float(before[14:].mean()-before[:14].mean())
        observed=float(after.mean()-before.mean())
        # Paired weekly blocks, preserving weekday composition; descriptive interval only.
        changes=after.reshape(4,7).mean(axis=1)-before.reshape(4,7).mean(axis=1)
        rng=np.random.default_rng(20261124)
        boot=changes[rng.integers(0,4,size=(2000,4))].mean(axis=1)
        lo,hi=np.quantile(boot,[.025,.975])
        out.append({"station_id":e["station_id"],"station_name":e["station_name"],"event_date":e["event_date"],
          "weekly_pre_difference":weekly,"pre_weekly_slope":float(np.polyfit(np.arange(4),weekly,1)[0]),
          "pre_placebo_difference_daily":placebo,"observed_difference_daily":observed,
          "placebo_adjusted_difference_daily":observed-placebo,"sign_changes_after_placebo":bool(observed*(observed-placebo)<0),
          "weekly_block_interval":[float(lo),float(hi)],"interval_contains_zero":bool(lo<=0<=hi),
          "causal_effect_verified":False})
    return {"city":"seoul","source_revision":scope("seoul")["revision"],
      "source_sha256":hashlib.file_digest(source.open("rb"),"sha256").hexdigest(),"case_count":len(out),"cases":out,
      "sign_change_count":sum(r["sign_changes_after_placebo"] for r in out),
      "interval_contains_zero_count":sum(r["interval_contains_zero"] for r in out),
      "method":"실제 개설55사례의 기존 대상·비교지역 고정. 사전4주 차이·사전14일 가짜 시행일·주간쌍4개 블록 부트스트랩2000회. 신규 후보 점수는 변경하지 않음.",
      "limitations":"주간 블록4개뿐인 탐색적 변동구간입니다. 평행추세 성립이나 독립 표본 신뢰구간을 입증하지 않습니다. 날씨·행사·시설·과거 위치·재고는 완전히 통제하지 못했고, 제안 후보는 미설치입니다.",
      "operational_update":False}
def intake(manifest=None):
    records=json.loads(Path(manifest).read_text())["records"] if manifest else []
    with (ROOT/"docs/completion-20261123/field-evidence-register.csv").open() as stream:
        candidates=list(csv.DictReader(stream))
    keys={(r["city"],r["site_id"]) for r in candidates}
    rows=[{**r,"validation":validate_record(r,Path(manifest).resolve().parent,candidates=keys)} for r in records]
    return {"candidate_count":len(candidates),"submitted_records":len(rows),
      "file_checks_passed":sum(r["validation"]["file_checks_passed"] for r in rows),"verified":False,
      "records":rows,"pending":[{"city":r["city"],"site_id":r["site_id"]} for r in candidates],
      "note":"빈 확인표는 방문 증거가 아닙니다. 제출 파일 검사 통과도 현장·인과 검증 완료를 뜻하지 않습니다."}
def run(manifest=None):
    save("source-audit.json",sources());print("source audit saved",flush=True)
    save("evidence-intake.json",intake(manifest));print("evidence intake saved",flush=True)
    save("opening-robustness.json",opening_checks());print("opening robustness saved",flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--manifest");args=p.parse_args();run(args.manifest)

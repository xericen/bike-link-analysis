"""Read-only rack-snapshot context. Never writes masters, stocks or candidate scores."""
import copy,csv,json
from functools import lru_cache
from pathlib import Path
from datetime import date
from fastapi import HTTPException
from scripts.preprocess.import_seoul_capacity import distance,digest
ROOT=Path(__file__).resolve().parents[2];FILE=ROOT/"data/reference/seoul_capacity_202512.json"
@lru_cache(maxsize=2)
def load(stamp,size):
 r=json.loads(FILE.read_text())
 if digest(ROOT/r["master_path"])!=r["master_sha256"]:raise ValueError("Station master changed; rematch rack snapshot first")
 return r
def station_metric(row,usage,days):
 n=row.get("rack_count");rent=usage.get("rental_count") if usage else None
 return {"station_id":row["station_id"],"station_name":row["name"],"official_number":row["official_number"],
         "rack_count":n,"rental_count":rent,"return_count":usage.get("return_count") if usage else None,
         "rentals_per_rack_per_observed_day":rent/n/days if isinstance(rent,(int,float)) and n and days else None}
def nearby(site,rows):
 selected=[s for s in rows if distance((site["latitude"],site["longitude"]),(s["latitude"],s["longitude"]))<=500]
 return {"site_id":site["site_id"],"rank":site.get("rank"),"station_count_500m":len(selected),
         "rack_total_500m":sum(s["rack_count"] for s in selected),
         "id_matched_station_count":sum("station_id" in s for s in selected)}
@lru_cache(maxsize=16)
def compute(city,start,end,signature):
 r=load(FILE.stat().st_mtime_ns,FILE.stat().st_size)
 from backend.presentation import individual
 from backend.services import real_data
 from backend.services.planning import prepared as planning
 if individual.matches("seoul",start,end):
  stations=individual.packet("seoul","stations")["stations"];overview=individual.packet("seoul","overview");plan=individual.packet("seoul","planning")
 else:
  stations=real_data.region_stations("seoul",start,end);overview=real_data.overview("seoul",start,end);plan=planning("seoul",start,end)
 if (overview.get("period_start"),overview.get("period_end"))!=(start,end):raise ValueError("Period mismatch")
 dates=overview.get("observed_dates",[]);days=len(dates)
 lookup={s["station_id"]:s for s in stations};byid={s["station_id"]:s for s in r["stations"]}
 metrics={sid:station_metric(row,lookup.get(sid),days) for sid,row in byid.items()}
 raw=r["stations"]+r["unmatched"]
 relocation=[]
 for s in plan.get("relocation",{}).get("items",[])[:10]:
  row=metrics.get(s["station_id"])
  relocation.append({"station_id":s["station_id"],"station_name":s.get("station_name"),"rack_count":row["rack_count"] if row else None,
    "rentals_per_rack_per_observed_day":row["rentals_per_rack_per_observed_day"] if row else None,
    "net_outflow":s.get("net_outflow"),"rental_count":s.get("rental_count"),"return_count":s.get("return_count")})
 return {"available":True,"city":"seoul","period_start":start,"period_end":end,"observed_days":days,
   "snapshot_label":r["snapshot_label"],"source_name":r["source_name"],"source_url":r["source_url"],
   "source_rows":r["source_rows"],"matched_rows":r["matched_rows"],"unmatched_count":r["source_rows"]-r["matched_rows"],
   "source_rack_total":r["source_rack_total"],"matched_rack_total":r["matched_rack_total"],
   "stations":metrics,"candidates":[nearby(s,raw) for s in plan.get("new_sites",[])[:10]],"relocation":relocation,
   "period_note":"거치대는 2025년12월 스냅샷입니다. 다른 관측기간에도 같은 시설 기준을 참고하며 당시 수용 규모로 단정하지 않습니다.",
   "limitation":r["limitation"],"operational_update":False}
def read(city,start,end,station_id=None):
 if city not in ("seoul","all"):
  return {"available":False,"message":"이번 거치대 자료는 서울만 확보했습니다."}
 try:
  if date.fromisoformat(start)>date.fromisoformat(end):raise ValueError()
 except (ValueError,TypeError):raise HTTPException(422,"분석 기간을 확인하세요.")
 if not FILE.exists():return {"available":False,"message":"서울 거치대 자료 미확보"}
 try:
  base=ROOT/"data/derived/station-capacity"
  active=json.loads((base/"active.json").read_text());version=active["version"]
  import re
  if not re.fullmatch("[0-9a-f]{64}",version):raise ValueError("Invalid version")
  path=base/version/"bundle.json"
  signature=tuple((str(p),p.stat().st_size,p.stat().st_mtime_ns) for p in [path,base/"active.json"])
  packet=_bundle(str(path),signature,active["bundle_sha256"])
  for rel,meta in packet["inputs"].items():
   st=(ROOT/rel).stat()
   if (st.st_size,st.st_mtime_ns)!=(meta["size"],meta["mtime_ns"]):raise ValueError("Changed input")
  key=start+"~"+end
  if key not in packet["periods"]:return {"available":False,"message":"선택 기간의 거치대 보강 자료는 사전 계산되지 않았습니다."}
  result=copy.deepcopy(packet["periods"][key]);result["version"]=version
  metrics=result.pop("stations");sid=(station_id or "").removeprefix("seoul::")
  result["station"]=metrics.get(sid) if sid else None
  if sid and not result["station"]:result["station_note"]="이 ID는 거치대 자료와 검증 연결되지 않았습니다."
  return result
 except (OSError,ValueError,KeyError,TypeError):
  return {"available":False,"message":"거치대 자료 연결·기간을 다시 확인해야 합니다. 이전 결과로 대체하지 않습니다."}

@lru_cache(maxsize=2)
def _bundle(path,signature,expected_digest):
 if digest(path)!=expected_digest:raise ValueError("Changed bundle")
 packet=json.loads(Path(path).read_text())
 for rel,meta in packet["inputs"].items():
  if not rel.endswith(".sqlite") and digest(ROOT/rel)!=meta["sha256"]:raise ValueError("Changed evidence")
 return packet

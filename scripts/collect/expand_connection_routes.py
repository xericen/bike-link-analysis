"""Bounded offline route expansion for prepared new/existing candidates; no live UI routing."""
import argparse,hashlib,json,time,fcntl
from scripts.collect import route_cache
from pathlib import Path
from datetime import datetime,timezone
import requests
from backend.services.planning import prepared
from backend.research.method_validation import ROOT
from scripts.preprocess.import_seoul_capacity import distance
BASE=ROOT/"data/derived/connection-route-expansion";CACHE=ROOT/"data/raw/connection-route-expansion"
def run_unlocked(per_kind,max_requests):
 tasks=[]
 for city in ("seoul","daejeon","sejong"):
  p=prepared(city,"2025-12-01","2025-12-31")
  anchors=list(__import__("csv").DictReader((ROOT/"data/individual"/city/"transit_anchors.csv").open()))
  for kind,sites in (("new",p.get("new_sites",[])),("existing",[s for s in p.get("scenario_pool",[]) if s.get("kind")=="기존 취약"])):
   for site in sites[:per_kind]:
    pt=(site["latitude"],site["longitude"]);anchor=min(anchors,key=lambda a:distance(pt,(float(a["lat"]),float(a["lon"]))))
    tasks.append({"city":city,"kind":kind,"site_id":site.get("site_id") or site.get("station_id"),"latitude":pt[0],"longitude":pt[1],
     "anchor_id":anchor["stop_id"],"anchor_name":anchor["name"],"anchor_lat":float(anchor["lat"]),"anchor_lon":float(anchor["lon"])})
 CACHE.mkdir(parents=True,exist_ok=True);count=0;last=0;rows=[]
 for task in tasks:
  point=f'{task["longitude"]},{task["latitude"]};{task["anchor_lon"]},{task["anchor_lat"]}'
  straight=distance((task["latitude"],task["longitude"]),(task["anchor_lat"],task["anchor_lon"]))
  row={**task,"straight_m":straight,"routes":{}}
  for mode,profile in (("foot","foot"),("bike","cycling")):
   url=f"https://routing.openstreetmap.de/routed-{mode}/route/v1/{profile}/{point}"
   body=route_cache.load(CACHE,url)
   if route_cache.retryable(body) and count<max_requests:
    time.sleep(max(0,1.1-(time.monotonic()-last)));count+=1
    try:
     response=requests.get(url,params={"overview":"full","geometries":"geojson","steps":"false"},headers={"User-Agent":"BikeLinkAnalysis/1.0 educational analysis"},timeout=15)
     response.raise_for_status();body=response.json()
     if not isinstance(body,dict):raise ValueError("Provider returned a non-object")
     body["_retrieved_at"]=datetime.now(timezone.utc).isoformat()
     body=route_cache.object_json(json.dumps(body,allow_nan=False))
    except (requests.RequestException,ValueError):body={"code":"RequestFailed","_retrieved_at":datetime.now(timezone.utc).isoformat()}
    last=time.monotonic();route_cache.store(CACHE,url,body)
   if body is None:
    row["routes"][mode]={"status":"request_budget_not_run"}
   else:row["routes"][mode]=route_cache.decode(body,straight)
  rows.append(row);print(task["city"],task["kind"],task["site_id"],{k:v["status"] for k,v in row["routes"].items()},flush=True)
 out={"period":["2025-12-01","2025-12-31"],"rows":rows,"network_request_count":count,"max_requests":max_requests,"per_kind_per_city":per_kind,
  "note":"Same endpoints candidate→anchor model only, not dock-constrained complete journey or observed GPS. Foot vs bike detours. Official cycleway overlap unavailable."}
 from backend.presentation.connection_routes import activate,validate
 validate(out)
 version=hashlib.sha256(json.dumps(out,sort_keys=True,allow_nan=False).encode()).hexdigest();folder=BASE/version
 raw=json.dumps(out,ensure_ascii=False,indent=2,allow_nan=False)
 if folder.exists():
  if (folder/"results.json").read_text()!=raw:raise RuntimeError("Existing version does not match")
 else:
  folder.mkdir(parents=True,exist_ok=False);(folder/"results.json").write_text(raw)
 activate(folder)
 # Documentation is an export only, updated after validated activation.
 report=ROOT/"docs/team-improvements-20261203/route-expansion.json"
 report.parent.mkdir(parents=True,exist_ok=True);report.write_text(raw)
def run(per_kind,max_requests):
 if isinstance(per_kind,bool) or not isinstance(per_kind,int) or not 1<=per_kind<=10 or isinstance(max_requests,bool) or not isinstance(max_requests,int) or not 0<=max_requests<=60:raise ValueError("Invalid batch budget")
 BASE.mkdir(parents=True,exist_ok=True)
 with (BASE/"refresh.lock").open("a") as lock:
  fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
  return run_unlocked(per_kind,max_requests)
if __name__=="__main__":
 p=argparse.ArgumentParser();p.add_argument("--per-kind",type=int,default=1);p.add_argument("--max-requests",type=int,default=12);a=p.parse_args()
 if not 1<=a.per_kind<=10 or not 0<=a.max_requests<=60:p.error("per-kind1..10 and request budget0..60")
 run(a.per_kind,a.max_requests)

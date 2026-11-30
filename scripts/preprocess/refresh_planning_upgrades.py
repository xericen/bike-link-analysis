"""Versioned offline refresh. --check never computes; unchanged inputs reuse a version."""
import argparse,hashlib,json,os,time
from datetime import datetime,timezone
from pathlib import Path
from backend.research import method_validation as m,station_protocol as p,recovery_evaluation as e,planning_upgrades as u
ROOT=m.ROOT;BASE=ROOT/"data/derived/planning-upgrades";ACTIVE=BASE/"active.json"
OLD=ROOT/"docs/station-protocol-20261124-v1"
def sha(path):
 h=hashlib.sha256()
 with Path(path).open("rb") as f:
  for part in iter(lambda:f.read(8*1024*1024),b""):h.update(part)
 return h.hexdigest()
def inputs():
 old=json.loads((OLD/"inputs.json").read_text());paths=[
  Path(__file__),Path(u.__file__),Path(p.__file__),Path(e.__file__),Path(m.__file__),
  ROOT/"data/reference/individual_scopes.json",
  ROOT/"docs/conclusion-20261123/results.json",
  ROOT/"docs/usage-discovery-20261125-v1/inputs.json",
  ROOT/"docs/station-bottleneck-20261125-v1/registered-thresholds.json",
  ROOT/"data/processed/planning_population.json",ROOT/"data/processed/kpi_cache.sqlite",ROOT/"data/processed/kpi_inputs.json"]
 paths += list((ROOT/"backend/services").glob("*.py"))+list((ROOT/"backend/analysis").glob("*.py"))
 paths += [ROOT/"backend/presentation/individual.py"]
 conclusion=json.loads((ROOT/"docs/conclusion-20261123/results.json").read_text())
 paths += [ROOT/rel for rel in conclusion["inputs"]]
 for city in m.CITIES:
  paths += [ROOT/"data/individual"/city/n for n in ("analysis.sqlite","stations.csv","transit_anchors.csv","sources.json")]
  paths += [ROOT/"data/processed"/f"planning_{k}_{city}.json" for k in ("boundary","facilities")]
  paths += [OLD/(city+"-"+scope+suffix+".json") for scope in ("common","individual") for suffix in ("","-sample")]
  paths += [ROOT/"docs/usage-discovery-20261125-v1"/(city+"-"+scope+".json") for scope in ("common","individual")]
 result={}
 for path in sorted(set(paths)):
  st=path.stat();rel=str(path.relative_to(ROOT));prior=old.get(rel)
  if path.suffix==".sqlite" and prior and (st.st_size,st.st_mtime_ns)==(prior["size"],prior["mtime_ns"]):
   digest=prior["sha256"];proof="previous full hash, same size/mtime"
  else:digest=sha(path);proof="fresh hash"
  result[rel]={"sha256":digest,"size":st.st_size,"mtime_ns":st.st_mtime_ns,"proof":proof}
 return result
def atomic(path,value):
 path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix(".tmp")
 tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False));os.replace(tmp,path)
def valid_current():
 from backend.presentation.planning_upgrade_view import read
 r=read("all","common")
 if not r.get("available"):raise RuntimeError(r.get("message"))
 return r
def temporal_and_routes(city,scope,start,end):
 from backend.presentation.individual import scope as city_scope
 # Consume the pinned base routes/ranks only, not unrelated enriched follow-up results.
 report=json.loads((ROOT/"docs/conclusion-20261123/results.json").read_text())
 for rel,meta in report["inputs"].items():
  st=(ROOT/rel).stat()
  if (st.st_size,st.st_mtime_ns)!=(meta["size"],meta["mtime_ns"]):raise RuntimeError("Conclusion input changed: "+rel)
 full=next(row for row in report["individual_cities"] if row["city"]==city)
 if full["source_revision"]!=city_scope(city)["revision"]:raise RuntimeError("Conclusion revision mismatch")
 months=[];year,month=int(start[:4]),int(start[5:7])
 while f"{year:04d}-{month:02d}"<=end[:7]:
  months.append(f"{year:04d}-{month:02d}");month+=1
  if month==13:month=1;year+=1
 histories=[];reviews=[]
 sites=full["candidates"]
 if scope=="common":
  from backend.services.planning import prepared
  sites=prepared(city,start,end)["new_sites"][:3]
 for site in sites:
  ranks={r["month"]:r["rank"] for r in site.get("monthly_ranks",[])} if scope=="individual" else {start[:7]:site["rank"]}
  selected=[{"month":mo,"rank":ranks.get(mo)} for mo in months]
  known=[r["rank"] for r in selected if r["rank"] is not None]
  histories.append({"site_id":site["site_id"],"original_rank":site["rank"],
    "points":selected,"known_months":len(known),"displayed_months":len(months),
    "top10_months":sum(x<=10 for x in known),"note":"전체기간 선택 후보의 월별 순위 관측; 미래 예측이 아니며 공백은 0위가 아님"})
  route=site.get("route",{});match=(full["period_start"],full["period_end"])==(start,end)
  gain=route.get("improvement_minutes") if match and route.get("status")=="model_connected" else None
  overhead=route.get("assumed_pickup_return_seconds")
  gain5=gain-(300-overhead)/60 if gain is not None and isinstance(overhead,(int,float)) else None
  reviews.append({"site_id":site["site_id"],"original_rank":site["rank"],
     "model_gain_minutes":gain,"gain_5min":gain5 if gain5 is not None else float("-inf"),
     "route_status":route["status"] if match else "period_unlinked",
     "top10_fraction":sum(x<=10 for x in known)/len(known) if known else 0,
     "known_months":len(known),"model_note":"기본 현재 OSM 경로·대여반납 가정. 후속 대안 경로와 구분. 실측 효과 아님"})
 ordered=u.review_order(reviews)
 for row in ordered:
  if row["gain_5min"]==float("-inf"):row["gain_5min"]=None
 return histories,ordered
def window_map(city,scope):
 source=json.loads((ROOT/"docs/usage-discovery-20261125-v1"/(city+"-"+scope+".json")).read_text())
 result={}
 for window in ("morning","evening"):
  rows=[r for r in source["imbalance"]["station_windows"] if r["window"]==window and r["persistent"]]
  rows.sort(key=lambda r:(-abs(r["net_outflow"]),r["station_id"]))
  keys=("station_id","station_name","latitude","longitude","net_outflow","rental_count","return_count","same_direction_days","observed_days","direction")
  result[window]={"total":len(rows),"displayed":min(100,len(rows)),
                 "stations":[{k:r[k] for k in keys} for r in rows[:100]]}
 return result
def run(check=False,amend=False,reuse=None):
 if check:return valid_current()
 manifest=inputs();version=hashlib.sha256(json.dumps(manifest,sort_keys=True).encode()).hexdigest()
 target=BASE/version
 if target.exists():
  pointer=json.loads(ACTIVE.read_text()) if ACTIVE.exists() else {}
  if pointer.get("version")!=version:raise RuntimeError("Existing inactive/partial version: inspect it; no automatic overwrite")
  return valid_current()
 if not amend:raise RuntimeError("Use --exploratory-amendment to record previously seen data exploration; this is not a holdout run")
 reuse_dir=None
 if reuse:
  if len(reuse)!=64 or any(c not in "0123456789abcdef" for c in reuse):raise ValueError("Invalid reuse version")
  reuse_dir=BASE/reuse;prior_inputs=json.loads((reuse_dir/"inputs.json").read_text())
  audit=json.loads((reuse_dir/"audit.json").read_text());assert audit["passed"]
  for name,digest in audit["artifacts"].items():assert sha(reuse_dir/name)==digest
  for name,meta in prior_inputs.items():
   if name!=str(Path(__file__).relative_to(ROOT)):
    assert name in manifest and manifest[name]["sha256"]==meta["sha256"],"Changed experiment dependency: "+name
 target.mkdir(parents=True)
 atomic(target/"inputs.json",manifest)
 protocol={"created_at":datetime.now(timezone.utc).isoformat(),"version":version,
   "amendment":"2026-11-28 user requested exploratory implementation of two registered variants. Prior unexecuted records retained; no retrospective holdout or performance guarantee.",
   "methods":u.METHODS,"sample":"same100 prior stratified masks per city/scope, never drop impossible cases",
   "top_k":[10,20],"match_m":300,"score":"same equal percentile feature order; anchor125 uses clipped125m-cell gap",
   "anchor125":"fixed125m lattice <=300m official anchor, >300m remaining station clearance",
   "p25":"registered city common-period nearest-station p25; fixed across scopes; includes previously seen position distribution",
   "operational_update":False,"holdout_budget_consumed":False,"reused_experiment_version":reuse}
 atomic(target/"protocol.json",protocol);scopes=json.loads((ROOT/"data/reference/individual_scopes.json").read_text())["cities"]
 thresholds=json.loads((ROOT/"docs/station-bottleneck-20261125-v1/registered-thresholds.json").read_text())
 summary={"version":version,"built_at":protocol["created_at"],"cities":{}}
 for city in m.CITIES:
  if not reuse_dir:
   full=e.load(city,scopes[city]["start"],scopes[city]["end"])
   static=p.prepare(full[0],full[1],full[2],full[3],full[4],city);u.augment(static,full[0],full[3],full[4],city)
  for scope in ("common","individual"):
   info={"start":m.START,"end":m.END} if scope=="common" else scopes[city]
   if not reuse_dir:
    data=e.load(city,m.START,m.END) if scope=="common" else full
    info=data[-1];graph=p.od_index(static,data[5]);lookup={s["station_id"]:s for s in data[1]}
   prior=json.loads((OLD/(city+"-"+scope+".json")).read_text())
   if (prior["period_start"],prior["period_end"])!=(info["start"],info["end"]):raise RuntimeError("Baseline period changed; register a new baseline first")
   rows=[];tick=time.perf_counter()
   reused=json.loads((reuse_dir/(city+"-"+scope+"-cases.json")).read_text()) if reuse_dir else None
   for j,oldrow in enumerate(prior["rows"]):
    sid=oldrow["station_id"]
    if reused is not None:
     row=reused[j];assert row["station_id"]==sid
    else:
     if sid not in lookup:raise RuntimeError("Masked station missing: register new sampling, do not silently skip")
     row=u.evaluate(static,graph,lookup[sid],city,float(thresholds[city]))
    baseline=row["methods"]["legacy300"];old=oldrow["methods"]["legacy_equal"]
    assert baseline["best_rank"]==old["best_rank"] and baseline["candidate_count"]==old["candidate_count"],(city,scope,sid,"baseline changed")
    assert row["audit"]["source_trips"]==row["audit"]["retained_trips"]+row["audit"]["removed_trips"]
    rows.append(row)
   atomic(target/(city+"-"+scope+"-cases.json"),rows)
   monthly,review=temporal_and_routes(city,scope,info["start"],info["end"])
   value={"city":city,"scope":scope,"period_start":info["start"],"period_end":info["end"],
      "experiments":u.aggregate(rows),"monthly":monthly,"review_order":review,
      "window_map":window_map(city,scope),"threshold_p25_m":thresholds[city],
      "review_scope":"보유된 기본 상위3후보만 비교, 공간 점수순 유지; 현재 OSM 모델의 조건부 검토순서",
      "monthly_scope":"전체 선택은 12월 후보의 당월 순위만, 개별은 전체기간 후보의 월별 기존순위; 결측/미평가월은 빈칸",
      "experiment_note":"이미 탐색한 자료·동일표본 재사용의 탐색 비교. 최적 위치·독립 정확도 증명 아님",
      "seconds":time.perf_counter()-tick}
   summary["cities"][city+"-"+scope]=value
   print(city,scope,{k:(v["generated"],v["hits10"]) for k,v in value["experiments"].items()},flush=True)
 for rel,meta in manifest.items():
  st=(ROOT/rel).stat()
  if(st.st_size,st.st_mtime_ns)!=(meta["size"],meta["mtime_ns"]):raise RuntimeError("Input changed during build: "+rel)
 atomic(target/"summary.json",summary)
 artifacts={p.name:sha(p) for p in target.glob("*.json")}
 atomic(target/"audit.json",{"passed":True,"baseline_parity":600,"masked_cases":600,"artifacts":artifacts,"version":version})
 atomic(ACTIVE,{"version":version,"published_at":datetime.now(timezone.utc).isoformat(),"source":"offline verified refresh"})
 return summary
if __name__=="__main__":
 parser=argparse.ArgumentParser(__doc__);parser.add_argument("--check",action="store_true");parser.add_argument("--exploratory-amendment",action="store_true")
 parser.add_argument("--reuse-experiments");a=parser.parse_args();r=run(a.check,a.exploratory_amendment,a.reuse_experiments);print(json.dumps({"available":r.get("available",True),"version":r.get("version")}))

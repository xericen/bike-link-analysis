"""Three-city common-December100 masked stations; exploration, never independent holdout."""
import json,hashlib,os
from pathlib import Path
from backend.research import recovery_evaluation as e,station_protocol as p,connection_masking as cm,method_validation as m
ROOT=m.ROOT;BASE=ROOT/"data/derived/connection-masking"
def run():
 pointer=json.loads((ROOT/"data/derived/connection-review/active.json").read_text())
 source=ROOT/"data/derived/connection-review"/pointer["version"]/"results.json";data=json.loads(source.read_text())
 thresholds=json.loads((ROOT/"docs/station-bottleneck-20261125-v1/registered-thresholds.json").read_text())
 protocol={"period":["2025-12-01","2025-12-31"],"pool":"same500m legacy lattice, registered p25 remaining-station clearance; retained-demand/facility support",
  "methods":["equal","demand","connection"],"top_k":[10,20],"matching_m":300,"seed":"existing stratified100 per city",
  "exploration":True,"independent_holdout":False,"operational_update":False,
  "leakage_rule":"Remove hidden station OD at both ends; also remove every near-anchor connection involving it before scoring",
  "coordinate_rule":"candidate geometry uses existing fixed master; connection classes use audited attachment snapshot, a distinct declared reference",
  "tie":"ascending fixed candidate ID; zero features reported not discarded","registered_before_run":True}
 report={"protocol":protocol,"source_version":pointer["version"],"cities":[]}
 for city in ("seoul","daejeon","sejong"):
  raw=e.load(city,*protocol["period"]);static=p.prepare(raw[0],raw[1],raw[2],raw[3],raw[4],city);graph=p.od_index(static,raw[5])
  prior=json.loads((ROOT/"docs/station-protocol-20261124-v1"/(city+"-common.json")).read_text())
  byid={s["station_id"]:s for s in raw[1]};flows=next(c["connection_flows"] for c in data["cities"] if c["city"]==city)
  rows=[cm.evaluate(static,graph,byid[x["station_id"]],city,thresholds[city],flows) for x in prior["rows"]]
  metrics={}
  for name in protocol["methods"]:
   metrics[name]={"n":len(rows),"generated":sum(r["methods"][name]["generated"] for r in rows),
    "hits10":sum(r["methods"][name]["hit10"] for r in rows),"hits20":sum(r["methods"][name]["hit20"] for r in rows),
    "mean_unique_linked_homes_top10":sum(r["methods"][name]["unique_linked_home_count_top10"] for r in rows)/len(rows),
    "random_expected10":sum(r["methods"][name]["random_expected10"] for r in rows)}
  assert all(len({v["candidate_count"] for v in r["methods"].values()})==1 and r["hidden_connection_feature"]==0 for r in rows)
  report["cities"].append({"city":city,"metrics":metrics,"rows":rows});print(city,metrics,flush=True)
 version=hashlib.sha256(json.dumps({"source":pointer["sha256"],"script":m.sha(Path(__file__)),"logic":m.sha(Path(cm.__file__)),"protocol":protocol},sort_keys=True).encode()).hexdigest()
 report["version"]=version;target=BASE/version
 if target.exists():raise RuntimeError("Existing version retained")
 target.mkdir(parents=True);out=target/"results.json";out.write_text(json.dumps(report,ensure_ascii=False,indent=2))
 temp=BASE/"active.tmp";temp.write_text(json.dumps({"version":version,"sha256":m.sha(out)}));os.replace(temp,BASE/"active.json")
 (ROOT/"docs/team-improvements-20261203/masking.json").write_bytes(out.read_bytes())
if __name__=="__main__":run()

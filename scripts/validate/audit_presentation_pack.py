"""Audit evidence values, source hashes and local links without external calls."""
import json,re,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/"docs/presentation-ready-20261126"
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def run():
 manifest=json.loads((OUT/"manifest.json").read_text())
 for rel,h in manifest["sources"].items():assert sha(ROOT/rel)==h,rel
 for name,h in manifest["artifacts"].items():assert sha(OUT/name)==h,name
 rows=json.loads((OUT/"candidates.json").read_text())
 assert len(rows)==3 and len({r["city"] for r in rows})==3
 for row in rows:
  packet=json.loads((OUT/(row["city"]+"-source.json")).read_text())["cities"][0]
  source=next(s for s in packet["candidates"] if s["rank"]==1)
  assert row["site_id"]==source["site_id"] and row["nearby_rentals_1000m"]==source["nearby_rentals_1000m"]
  assert row["period_start"]==packet["period_start"] and row["period_end"]==packet["period_end"]
  assert abs(row["added_area_km2"]*1e6-source["potential_added_area_m2"])<1e-8
  if row["route_status"]!="model_connected":assert row["model_gain_minutes"] is None
 links=0
 for file in OUT.glob("*.md"):
  for ref in re.findall(r"\]\(([^)]+)\)",file.read_text()):
   if "://" in ref:continue
   rel=ref.split("#")[0]
   if rel:assert(file.parent/rel).exists(),(file,rel);links+=1
 live=json.loads((OUT/"live-questions.json").read_text())
 assert len(live["questions"])==3
 assert sum(q["state"]=="client_error" for q in live["questions"])==1
 for city in ("daejeon","sejong"):
  replay=json.loads((OUT/(city+"-replayed-response.json")).read_text())
  assert replay["result"]["answer_basis"]=="tool_summary" and not replay["result"]["completion_validation"]["passed"]
 accounting=json.loads((OUT/"provider-accounting.json").read_text())
 assert accounting["known_total_tokens"]==32118 and accounting["new_model_retry_count"]==0
 result={"passed":True,"candidate_rows":3,"local_links":links,"live_questions":3,
   "live_all_success":False,"paid_tokens_reported":32118,"external_calls_in_this_audit":0,
   "source_and_kpi_scores_changed":False,"team_names_confirmed":False,
   "artifacts":{p.name:sha(p) for p in OUT.iterdir() if p.is_file()}}
 target=OUT/"verification.json"
 if target.exists():raise FileExistsError(target)
 target.write_text(json.dumps(result,ensure_ascii=False,indent=2));print(json.dumps({k:v for k,v in result.items() if k!="artifacts"}))
if __name__=="__main__":run()

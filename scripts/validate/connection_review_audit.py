"""Independent arithmetic / SQL / exact legacy checks; never rewrites operational outputs."""
import json,sqlite3,time
from pathlib import Path
from urllib.request import urlopen
from backend.presentation.connection_review import read
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/"docs/team-improvements-20261203"
def run():
 r=read("all");assert r["available"];assert len(r["cities"])==3 and len(r["routes"])==9
 expected={"seoul":(1954344,315,213,22),"daejeon":(368491,68,65,20),"sejong":(164366,115,106,20)}
 checks=[]
 for c in r["cities"]:
  count,am,pm,days=expected[c["city"]]
  assert sum(c["daily"].values())==c["trips"]==count
  with sqlite3.connect((ROOT/"data/individual"/c["city"]/"analysis.sqlite").resolve().as_uri()+"?mode=ro",uri=True) as db:
   actual=dict(db.execute("SELECT date,SUM(trip_count) FROM od_daily WHERE date BETWEEN '2025-12-01' AND '2025-12-31' GROUP BY date"))
  assert actual==c["daily"]
  link=c["links"][0];assert (link["morning"],link["evening"],link["both_days"])==(am,pm,days)
  for link in c["links"]:
   assert sum(x["morning"] for x in link["edges"])==link["morning"]
   assert sum(x["evening"] for x in link["edges"])==link["evening"]
   assert link["morning_share"]==link["morning"]/link["morning_origin_total"] and 0<=link["both_days"]<=22
  base=c["baseline"];reps=base["replicates"];assert len(reps)==20 and base["marginals_and_distance_preserved"]
  assert abs(sum(x["share"] for x in reps)/20-base["random_mean_share"])<1e-12
  assert abs(100*(base["observed_share"]-base["random_mean_share"])-base["difference_percentage_points"])<1e-12
  checks.append({"city":c["city"],"daily_sql_equal":True,"representative":c["links"][0]["station_id"],"baseline_changed":base["mean_changed_fraction"]})
 connected=[s for s in r["routes"] if s["break_even_pickup_return_seconds"] is not None]
 assert len(connected)==6
 assert sum(s["assumptions"][1]["gain_minutes"]>0 for s in connected)==5
 for s in r["routes"]:
  if s["break_even_pickup_return_seconds"] is not None:
   assert abs(s["assumptions"][1]["gain_minutes"]-(s["before_minutes"]-s["after_minutes"]))<1e-10
  assert s["official_cycleway_overlap_ratio"] is None and not s["field_verified"]
 # Full same-pool masking audit, compare equal-score benchmark and masks against saved earlier experiment.
 active=json.loads((ROOT/"data/derived/connection-masking/active.json").read_text())
 masked=json.loads((ROOT/"data/derived/connection-masking"/active["version"]/"results.json").read_text())
 old=json.loads((ROOT/"docs/planning-upgrades-20261128/results.json").read_text())
 for c in masked["cities"]:
  baseline=old["cities"][c["city"]+"-common"]["experiments"]["observed_p25"]
  assert c["metrics"]["equal"]["hits10"]==baseline["hits10"] and c["metrics"]["equal"]["hits20"]==baseline["hits20"]
  assert len(c["rows"])==100
  for row in c["rows"]:
   assert row["hidden_connection_feature"]==0
   assert row["audit"]["source_trips"]==row["audit"]["removed_trips"]+row["audit"]["retained_trips"]
   assert len({v["candidate_count"] for v in row["methods"].values()})==1
 http=[]
 for city in ("all","seoul","daejeon","sejong"):
  t=time.perf_counter()
  with urlopen("http://localhost:3000/bike-link-ui/api/connection-review?city="+city) as response:body=json.load(response);status=response.status
  assert body["available"] and body["version"]==r["version"]
  http.append({"city":city,"status":status,"seconds":time.perf_counter()-t})
 with urlopen("http://localhost:3000/bike-link-ui/api/connection-review?city=seoul&date_start=2025-01-01&date_end=2025-12-31") as response:
  assert not json.load(response)["available"]
 report={"version":r["version"],"cities":checks,"masked_cases":300,"masked_method_rows":900,"masking_equal_score_prior_parity":True,
  "route_connected":6,"route_model_faster":5,"route_model_slower":1,"route_unconfirmed":3,"http":http,
  "independent_holdout":False,"official_cycleway_geometry_obtained":False}
 (OUT/"audit.json").write_text(json.dumps(report,ensure_ascii=False,indent=2));print(json.dumps(report))
if __name__=="__main__":run()

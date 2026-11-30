"""Audit stored row-level results and operational invariants, no external calls."""
import json,math
from pathlib import Path
from backend.presentation import planning_upgrade_view as view
from backend.research import method_validation as m
from scripts.preprocess.refresh_planning_upgrades import BASE,ACTIVE
OUT=m.ROOT/"docs/planning-upgrades-20261128"
def run():
 active=json.loads(ACTIVE.read_text());folder=BASE/active["version"]
 r=view.read("all","common");assert r["available"]
 summary=json.loads((folder/"summary.json").read_text());cases=0;checks=0
 for key,c in summary["cities"].items():
  rows=json.loads((folder/(key+"-cases.json")).read_text())
  old=json.loads((m.ROOT/"docs/station-protocol-20261124-v1"/(key+".json")).read_text())["rows"]
  assert [x["station_id"] for x in rows]==[x["station_id"] for x in old]
  assert len(rows)==100
  for row,prior in zip(rows,old):
   assert row["audit"]["removed_trips"]==prior["audit"]["removed_trips"]
   assert row["audit"]["source_trips"]==row["audit"]["removed_trips"]+row["audit"]["retained_trips"]
   assert row["methods"]["legacy300"]["best_rank"]==prior["methods"]["legacy_equal"]["best_rank"]
   for method,result in row["methods"].items():
    rank=result["best_rank"];assert result["hit10"]==bool(rank and rank<=10)
    assert result["hit20"]==bool(rank and rank<=20)
    assert result["generated"]==(rank is not None) and 0<=result["random10"]<=1
    checks+=1
   cases+=1
  for method,metric in c["experiments"].items():
   assert metric["generated"]==sum(r["methods"][method]["generated"] for r in rows)
   assert metric["hits10"]==sum(r["methods"][method]["hit10"] for r in rows)
   assert math.isclose(metric["random_expected10"],sum(r["methods"][method]["random10"] for r in rows))
  for window in c["window_map"].values():
   assert window["displayed"]==len(window["stations"])<=100
   assert window["displayed"]<=window["total"]
   for s in window["stations"]:
    assert s["net_outflow"]==s["rental_count"]-s["return_count"]
    assert -90<=s["latitude"]<=90 and -180<=s["longitude"]<=180
  if c["scope"]=="common":
   from backend.services.planning import prepared
   expected=prepared(c["city"],c["period_start"],c["period_end"])["new_sites"][:3]
   assert [x["site_id"] for x in c["monthly"]]==[x["site_id"] for x in expected]
   for x,y in zip(c["monthly"],expected):
    assert x["points"]==[{"month":c["period_start"][:7],"rank":y["rank"]}]
  for s in c["monthly"]:
   values=[p["rank"] for p in s["points"] if p["rank"] is not None]
   assert s["known_months"]==len(values) and s["top10_months"]==sum(x<=10 for x in values)
  for row in c["review_order"]:
   if row["review_rank"] is not None:assert row["model_gain_minutes"]>0
   if c["scope"]=="common":assert row["route_status"]=="period_unlinked" and row["review_rank"] is None
 OUT.mkdir(exist_ok=True);out={"passed":True,"version":active["version"],"masked_cases":cases,"method_row_checks":checks,
       "baseline_and_audit_parity":True,"operational_update":False,"source_scope_count":len(summary["cities"])}
 (OUT/"audit.json").write_text(json.dumps(out,ensure_ascii=False,indent=2));print(json.dumps(out))
if __name__=="__main__":run()

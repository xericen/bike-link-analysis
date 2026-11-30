"""Audit snapshot lineage, frozen supply contexts and existing Solar tool results."""
import csv,json,time
from pathlib import Path
from urllib.request import urlopen
from scripts.preprocess.import_seoul_capacity import parse,match,digest
from backend.presentation.station_capacity import read,FILE,ROOT
from backend.agents.solar import run_tool
def run():
 outdir=ROOT/"docs/seoul-capacity-20261128";outdir.mkdir(exist_ok=True)
 r=json.loads(FILE.read_text());raw=ROOT/"data/raw/seoul-stations-202512-github.xlsx"
 assert digest(raw)==r["raw_sha256"] and digest(ROOT/r["master_path"])==r["master_sha256"]
 rows=parse(raw.read_bytes());masters=list(csv.DictReader((ROOT/r["master_path"]).open()))
 yes,no=match(rows,masters);assert yes==r["stations"] and no==r["unmatched"]
 out={"source_rows":len(rows),"matched":len(yes),"unmatched":len(no),"reasons":r["unmatched_reasons"],
   "raw_sha256":r["raw_sha256"],"source_racks":r["source_rack_total"],"matched_racks":r["matched_rack_total"],"api":[],"tool_checks":[]}
 for start in ("2025-12-01","2025-01-01"):
  u="http://localhost:3000/bike-link-ui/api/station-capacity?city=seoul&date_start="+start+"&date_end=2025-12-31&station_id=ST-10"
  t=time.perf_counter()
  with urlopen(u) as response:data=json.load(response);status=response.status
  elapsed=time.perf_counter()-t
  assert data["available"] and data["station"]["rack_count"]==10
  assert data["station"]["official_number"]=="108"
  expected=data["station"]["rental_count"]/10/data["observed_days"]
  assert data["station"]["rentals_per_rack_per_observed_day"]==expected
  out["api"].append({"start":start,"end":"2025-12-31","http_status":status,"seconds":elapsed,"version":data["version"],
    "station":data["station"],"candidate1":data["candidates"][0]})
 assert read("seoul","2025-12-01","2025-12-31","X")["station"] is None
 for name in ("get_station_details","get_site_planning","get_relocation_candidates"):
  args={"region_id":"seoul","date_range":{"date_start":"2025-01-01","date_end":"2025-12-31"}}
  if name=="get_station_details":args["station_id"]="ST-10"
  tool=run_tool(name,args);assert tool.get("rack_context",{}).get("available")
  out["tool_checks"].append({"tool":name,"capacity_available":True})
 out["paid_solar_call"]=False;out["operational_ranking_changed"]=False
 out["kpi_revision"]=json.loads((ROOT/"data/processed/kpi_inputs.json").read_text())["revision"]
 (outdir/"audit.json").write_text(json.dumps(out,ensure_ascii=False,indent=2));print(json.dumps(out,ensure_ascii=False))
if __name__=="__main__":run()

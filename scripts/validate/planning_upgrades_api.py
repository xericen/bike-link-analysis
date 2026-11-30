"""Local serving/performance check and no-op refresh invariant. No deployment."""
import json,time,subprocess,sys
from pathlib import Path
from urllib.request import urlopen
from backend.presentation import planning_upgrade_view as v
ROOT=Path(__file__).resolve().parents[2]
def run():
 pointer=ROOT/"data/derived/planning-upgrades/active.json";before=pointer.read_bytes();stamp=pointer.stat().st_mtime_ns
 rows=[]
 for city,scope in [("all","common"),("seoul","individual"),("daejeon","individual"),("sejong","individual")]:
  v._load.cache_clear();t=time.perf_counter();r=v.read(city,scope);cold=time.perf_counter()-t
  t=time.perf_counter();v.read(city,scope);warm=time.perf_counter()-t
  t=time.perf_counter()
  with urlopen("http://localhost:3000/bike-link-ui/api/planning-upgrades?city="+city+"&scope="+scope) as response:
   a=json.load(response);status=response.status
  http=time.perf_counter()-t
  assert a["available"] and a["version"]==r["version"]
  rows.append({"city":city,"scope":scope,"http_status":status,"reader_cache_cleared_seconds":cold,
    "reader_warm_seconds":warm,"local_http_seconds":http,"period":[a["period_start"],a["period_end"]],"city_count":len(a["cities"])})
 for flags in ([],["--refresh"]):
  subprocess.run([sys.executable,"-m","scripts.preprocess.update_planning_analysis",*flags],cwd=ROOT,check=True,capture_output=True)
 assert pointer.read_bytes()==before and pointer.stat().st_mtime_ns==stamp
 out={"version":a["version"],"queries":rows,"unchanged_refresh_did_not_publish":True,
   "kpi_revision":json.loads((ROOT/"data/processed/kpi_inputs.json").read_text())["revision"],
   "timing_note":"Current local process; cleared Python reader cache, not OS disk cache or external cold-start."}
 (ROOT/"docs/planning-upgrades-20261128/api.json").write_text(json.dumps(out,indent=2))
 print(json.dumps(out))
if __name__=="__main__":run()

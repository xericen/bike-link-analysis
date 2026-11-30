"""Offline two-scope context, immutable version activation; never changes operational KPI store."""
import hashlib,json,os
from pathlib import Path
from backend.presentation import station_capacity as c,individual
ROOT=c.ROOT;BASE=ROOT/"data/derived/station-capacity"
def run():
 paths=[c.FILE,Path(c.__file__),ROOT/"scripts/preprocess/import_seoul_capacity.py",individual.MANIFEST,
   ROOT/"data/individual/seoul/stations.csv",ROOT/"data/processed/kpi_cache.sqlite",ROOT/"data/processed/kpi_inputs.json",
   ROOT/"data/processed/analysis.sqlite",ROOT/"data/processed/stations.csv"]
 paths += [individual.folder("seoul")/(n+".json") for n in ("stations","overview","planning")]
 paths=[p for p in paths if p.exists()]
 inputs={os.path.relpath(p,ROOT):{"size":p.stat().st_size,"mtime_ns":p.stat().st_mtime_ns,
          "sha256":c.digest(p) if p.suffix!=".sqlite" else None} for p in paths}
 version=hashlib.sha256(json.dumps(inputs,sort_keys=True).encode()).hexdigest();folder=BASE/version
 if folder.exists():raise RuntimeError("Version already exists; do not overwrite")
 scope=individual.scope("seoul");periods={}
 for a,b in [("2025-12-01","2025-12-31"),(scope["start"],scope["end"])]:
  periods[a+"~"+b]=c.compute("seoul",a,b,version)
 for rel,meta in inputs.items():
  st=(ROOT/rel).stat();assert (st.st_size,st.st_mtime_ns)==(meta["size"],meta["mtime_ns"])
 folder.mkdir(parents=True)
 (folder/"bundle.json").write_text(json.dumps({"inputs":inputs,"periods":periods},ensure_ascii=False,indent=2))
 temporary=BASE/"active.tmp";temporary.write_text(json.dumps({"version":version,"bundle_sha256":c.digest(folder/"bundle.json")}));os.replace(temporary,BASE/"active.json")
 print(json.dumps({"version":version,"periods":list(periods)}))
if __name__=="__main__":run()

"""Coordinate verified upstream data -> immutable derivative bundle -> atomic activation."""
import argparse,fcntl,json,subprocess,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def once(refresh):
 from backend.presentation.planning_upgrade_view import read
 current=read("all","common")
 if current.get("available"):
  print(json.dumps({"status":"unchanged","version":current["version"]}));return
 if not refresh:raise RuntimeError("Derived results are stale/missing; refresh after upstream data and evidence validation")
 lock=ROOT/"data/derived/planning-upgrades/refresh.lock";lock.parent.mkdir(parents=True,exist_ok=True)
 with lock.open("a") as stream:
  fcntl.flock(stream,fcntl.LOCK_EX|fcntl.LOCK_NB)
  # Source guards in the builder refuse stale baseline periods/cases. Never overwrite upstream files.
  subprocess.run([sys.executable,"-m","scripts.preprocess.refresh_planning_upgrades","--exploratory-amendment"],cwd=ROOT,check=True)
  subprocess.run([sys.executable,"-m","scripts.preprocess.refresh_planning_upgrades","--check"],cwd=ROOT,check=True)
if __name__=="__main__":
 parser=argparse.ArgumentParser(__doc__);parser.add_argument("--refresh",action="store_true");parser.add_argument("--watch",action="store_true");parser.add_argument("--interval",type=int,default=30)
 args=parser.parse_args()
 if args.interval<5:parser.error("interval must be >=5 seconds")
 while True:
  try:once(args.refresh)
  except (RuntimeError,subprocess.CalledProcessError,BlockingIOError) as e:
   print(json.dumps({"status":"refresh_required","message":str(e),"next":"Verify/rebuild normalized data, full-period aggregates, baseline experiment and window evidence first; keep earlier versions."}),flush=True)
   if not args.watch:raise SystemExit(1)
  if not args.watch:break
  time.sleep(args.interval)

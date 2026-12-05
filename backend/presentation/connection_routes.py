"""Verified immutable route bundle. Documentation copies are never runtime inputs."""
from backend.presentation.json_evidence import object_json
import copy,hashlib,json,re,os,math
from functools import lru_cache
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];BASE=ROOT/"data/derived/connection-route-expansion"
def validate(value):
 if not isinstance(value,dict) or value.get("period")!=["2025-12-01","2025-12-31"] or not isinstance(value.get("rows"),list):
  raise ValueError("Route bundle period/schema mismatch")
 if any(not isinstance(r,dict) or r.get("city") not in ("seoul","daejeon","sejong") or not isinstance(r.get("routes"),dict) for r in value["rows"]):
  raise ValueError("Invalid route row")
 for row in value["rows"]:
  if not row["routes"]:raise ValueError("Missing route modes")
  for mode,part in row["routes"].items():
   if mode not in ("bike","foot") or not isinstance(part,dict) or part.get("status") not in ("model_connected","unconfirmed","request_budget_not_run"):
    raise ValueError("Invalid route mode/status")
   if part["status"]=="model_connected":
    for key in ("distance_m","duration_s","detour_ratio","snap_max_m"):
     v=part.get(key)
     if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or v<0:raise ValueError("Invalid confirmed route metric")
    if part["distance_m"]<=0 or part["detour_ratio"]<=0 or part["snap_max_m"]>50:raise ValueError("Unverified route cannot be confirmed")
 return value
@lru_cache(maxsize=2)
def load(path,stamp,size,expected):
 raw=Path(path).read_bytes()
 if hashlib.sha256(raw).hexdigest()!=expected:raise ValueError("Route bundle changed")
 return validate(object_json(raw))
def read(city):
 try:
  pointer=object_json((BASE/"active.json").read_text());version=pointer["version"]
  if not isinstance(version,str) or not re.fullmatch("[0-9a-f]{64}",version):raise ValueError("Invalid version")
  path=BASE/version/"results.json";st=path.stat()
  result=copy.deepcopy(load(str(path),st.st_mtime_ns,st.st_size,pointer["sha256"]))
  result["rows"]=[r for r in result["rows"] if city=="all" or r["city"]==city];result["available"]=True;result["version"]=version
  return result
 except (OSError,ValueError,KeyError,TypeError):
  return {"available":False,"message":"추가 경로 버전·무결성 확인이 필요합니다."}
def activate(folder):
 folder=Path(folder).resolve()
 if folder.parent!=BASE.resolve() or not re.fullmatch("[0-9a-f]{64}",folder.name):raise ValueError("Bundle must be an immutable version")
 raw=(folder/"results.json").read_bytes();validate(object_json(raw))
 pointer={"version":folder.name,"sha256":hashlib.sha256(raw).hexdigest()}
 temporary=BASE/"active.tmp";temporary.write_text(json.dumps(pointer));os.replace(temporary,BASE/"active.json")
 return pointer

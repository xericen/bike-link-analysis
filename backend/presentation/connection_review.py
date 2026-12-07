"""Read immutable common-December OD and separately labelled 10-month route evidence."""
from backend.presentation.json_evidence import object_json
import copy,hashlib,json,re
from functools import lru_cache
from pathlib import Path
from fastapi import HTTPException
ROOT=Path(__file__).resolve().parents[2];BASE=ROOT/"data/derived/connection-review"
@lru_cache(maxsize=2)
def load(path,signature,expected):
 raw=Path(path).read_bytes()
 if hashlib.sha256(raw).hexdigest()!=expected:raise ValueError("Artifact hash mismatch")
 return object_json(raw)
def read(city="all",start=None,end=None):
 if city not in ("all","seoul","daejeon","sejong"):raise HTTPException(404,"지원하지 않는 도시입니다.")
 if (start or end) and (start,end)!=("2025-12-01","2025-12-31"):
  return {"available":False,"message":"이 연결 구간 검증은 공통2025-12 자료만 준비했습니다. 다른 기간으로 대체하지 않습니다.","available_period":{"start":"2025-12-01","end":"2025-12-31"}}
 try:
  pointer=object_json((BASE/"active.json").read_text());v=pointer["version"]
  if not re.fullmatch("[0-9a-f]{64}",v):raise ValueError("Bad version")
  path=BASE/v/"results.json";signature=(path.stat().st_size,path.stat().st_mtime_ns)
  result=copy.deepcopy(load(str(path),signature,pointer["sha256"]))
  result["cities"]=[r for r in result["cities"] if city=="all" or r["city"]==city]
  result["routes"]=[r for r in result["routes"] if city=="all" or r["city"]==city]
  result.pop("inputs",None)
  for c in result["cities"]:c.pop("connection_flows",None)
  result["masking"]=masking(city,v)
  result["route_expansion"]=route_expansion(city)
  from backend.presentation.candidate_overlap import read as overlap_read
  result["candidate_overlap"]=overlap_read(city,v)
  result["available"]=True;result["score_update"]=False
  return result
 except (OSError,KeyError,ValueError,TypeError):return {"available":False,"message":"연결 구간 사전 계산 자료를 확인해야 합니다."}
def tool(city,start=None,end=None):
 r=read(city,start,end)
 if not r.get("available"):return r
 for c in r["cities"]:
  c["links"]=c["links"][:3]
  for link in c["links"]:link.pop("edges",None)
  c.pop("daily",None);c["baseline"].pop("replicates",None)
 for route in r["routes"]:
  for segment in route["segments"]:segment.pop("geometry",None)
 for route in r.get("route_expansion",{}).get("rows",[]):
  for part in route.get("routes",{}).values():part.pop("geometry",None)
 r.pop("source_audit",None)
 # Detailed station membership is for the UI map; avoid inflating AI context.
 for c in r.get("candidate_overlap",{}).get("cities",[]):
  c.pop("stations",None);c.pop("states",None)
 return r

def masking(city,source_version):
 try:
  base=ROOT/"data/derived/connection-masking";p=object_json((base/"active.json").read_text());version=p["version"]
  if not re.fullmatch("[0-9a-f]{64}",version):raise ValueError("Bad version")
  path=base/version/"results.json";data=load(str(path),(path.stat().st_size,path.stat().st_mtime_ns),p["sha256"])
  if data["source_version"]!=source_version:raise ValueError("Source revision mismatch")
  return {"available":True,"protocol":data["protocol"],"version":version,
    "cities":[{"city":r["city"],"metrics":r["metrics"]} for r in data["cities"] if city=="all" or r["city"]==city]}
 except (OSError,ValueError,KeyError,TypeError):return {"available":False,"message":"새 연결수요 점수 비교가 아직 준비되지 않았습니다."}

def route_expansion(city):
 from backend.presentation.connection_routes import read
 return read(city)

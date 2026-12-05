"""Immutable attempt cache. Transport failures are retryable within the explicit batch budget."""
import hashlib,json,math,os,tempfile,uuid
from pathlib import Path
from backend.presentation.json_evidence import object_json
def key(url):return hashlib.sha256(url.encode()).hexdigest()
def load(base,url):
 stem=key(url);files=[Path(base)/(stem+".json")]
 folder=Path(base)/stem
 if folder.exists():files.extend(folder.glob("*.json"))
 files=sorted((p for p in files if p.exists()),key=lambda p:p.stat().st_mtime_ns,reverse=True)
 for file in files:
  try:return object_json(file.read_text())
  except (OSError,ValueError,TypeError):continue
 return None
def store(base,url,body):
 folder=Path(base)/key(url);folder.mkdir(parents=True,exist_ok=True)
 raw=json.dumps(body,ensure_ascii=False,allow_nan=False);object_json(raw)
 file=folder/(uuid.uuid4().hex+".json")
 with tempfile.NamedTemporaryFile("w",dir=folder,delete=False) as f:
  f.write(raw);temporary=Path(f.name)
 os.replace(temporary,file)
 return file
def retryable(body):
 return not isinstance(body,dict) or body.get("code")=="RequestFailed"
def metric(value,positive=False):
 return not isinstance(value,bool) and isinstance(value,(int,float)) and math.isfinite(value) and (value>0 if positive else value>=0)
def decode(body,straight):
 if not isinstance(body,dict):return {"status":"unconfirmed","reason":"invalid_provider_object"}
 result={"status":"unconfirmed","provider_code":body.get("code"),"retrieved_at":body.get("_retrieved_at")}
 routes=body.get("routes");points=body.get("waypoints")
 if body.get("code")!="Ok" or not isinstance(routes,list) or not routes or not isinstance(routes[0],dict) or not isinstance(points,list) or len(points)!=2:return result
 snaps=[p.get("distance") if isinstance(p,dict) else None for p in points]
 if not all(metric(v) for v in snaps):return {**result,"reason":"invalid_snap"}
 snap=max(snaps);r=routes[0]
 if snap>50:return {**result,"snap_over_50m":True}
 if not metric(r.get("distance"),True) or not metric(r.get("duration")) or not metric(straight,True):return {**result,"reason":"invalid_route_metrics"}
 return {"status":"model_connected","distance_m":r["distance"],"duration_s":r["duration"],
   "detour_ratio":r["distance"]/straight,"snap_max_m":snap,"geometry":r.get("geometry"),"retrieved_at":body.get("_retrieved_at")}

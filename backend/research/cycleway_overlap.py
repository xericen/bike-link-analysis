"""Optional real WGS84 line input. Never infer paths between road endpoints."""
import math
from datetime import date
from urllib.parse import urlsplit
from shapely.geometry import shape
from shapely.ops import transform,unary_union
from pyproj import Transformer
PROJECT=Transformer.from_crs(4326,5179,always_xy=True).transform
def projected_line(geometry):
 if not isinstance(geometry,dict) or geometry.get("type") not in ("LineString","MultiLineString"):
  raise ValueError("Real line geometry required")
 try:
  line=shape(geometry)
  if not line.is_valid or line.is_empty:raise ValueError("Invalid line")
  left,bottom,right,top=line.bounds
  if not all(math.isfinite(v) for v in (left,bottom,right,top)) or not (124<=left<=right<=132 and 33<=bottom<=top<=39):
   raise ValueError("Input must be Korean WGS84 lon/lat")
  projected=transform(PROJECT,line)
  if not projected.is_valid or not math.isfinite(projected.length) or projected.length<=0:raise ValueError("Invalid projected length")
  return projected
 except (TypeError,KeyError,OverflowError) as exc:raise ValueError("Invalid coordinates") from exc
def overlap(route_geojson,official,source_url,source_date,tolerances=(0,5,10)):
 try:
  url=urlsplit(source_url);date.fromisoformat(source_date)
  if url.scheme!="https" or not url.netloc:raise ValueError()
 except (ValueError,TypeError,AttributeError):raise ValueError("Official HTTPS source and ISO date required")
 if not isinstance(official,dict) or official.get("type")!="FeatureCollection" or not official.get("features"):raise ValueError("Real line features required")
 limits=list(tolerances)
 if not limits or any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or v<0 for v in limits):
  raise ValueError("Finite nonnegative tolerances required")
 lines=[projected_line(f.get("geometry")) for f in official["features"] if isinstance(f,dict)]
 if len(lines)!=len(official["features"]):raise ValueError("Invalid feature")
 route=projected_line(route_geojson);roads=unary_union(lines)
 result=[]
 for metres in limits:
  covered=route.intersection(roads if metres==0 else roads.buffer(metres)).length
  if not math.isfinite(covered):raise ValueError("Invalid overlap length")
  result.append({"tolerance_m":metres,"covered_m":covered,"route_m":route.length,"ratio":min(1,covered/route.length)})
 return {"source_url":source_url,"source_date":source_date,"results":result,
         "note":"Official line spatial proximity, not guaranteed legal cycling, safety, or actual GPS travel."}

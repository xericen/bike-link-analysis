"""Frozen-period connection evidence. Pure helpers keep facts, models and field work separate."""
import math
def break_even(before,after,assumed_seconds):
 if any(not isinstance(v,(int,float)) or not math.isfinite(v) for v in (before,after,assumed_seconds)):return None
 return assumed_seconds+60*(before-after)
def route_review(site,city,period):
 r=site["route"];before=r.get("before_minutes");after=r.get("after_minutes");assumed=r.get("assumed_pickup_return_seconds")
 threshold=break_even(before,after,assumed) if r.get("status")=="model_connected" else None
 states=[]
 for seconds in (0,120,300,600):
  gain=None if threshold is None else (threshold-seconds)/60
  states.append({"pickup_return_seconds":seconds,"gain_minutes":gain,
                 "verdict":"미확인" if gain is None else "연계 유리" if gain>0 else "연계 불리" if gain<0 else "동일"})
 segments=[]
 for key,kind in (("before_walk","직접 도보"),("bike_to_dock","자전거"),("walk_to_anchor","반납 후 도보")):
  part=r.get(key) or {}
  segments.append({"kind":kind,"distance_m":part.get("distance_m"),"duration_s":part.get("duration_s"),"geometry":part.get("geometry"),"retrieved_at":part.get("retrieved_at")})
 lat,lon=site["latitude"],site["longitude"];end=(r.get("dock_latitude"),r.get("dock_longitude"))
 direct=None
 if all(isinstance(v,(int,float)) for v in end):
  from scripts.preprocess.import_seoul_capacity import distance
  direct=distance((lat,lon),end)
 bike=r.get("bike_to_dock") or {};road=bike.get("distance_m")
 ratio=road/direct if isinstance(road,(int,float)) and direct and direct>0 else None
 return {"city":city,"site_id":site["site_id"],"rank":site["rank"],"district":site["district"],
  "latitude":lat,"longitude":lon,"anchor_name":r.get("anchor_name"),"dock_station_id":r.get("dock_station_id"),
  "period_label":period,"route_status":r["status"],"before_minutes":before,"after_minutes":after,
  "break_even_pickup_return_seconds":threshold,"assumptions":states,"segments":segments,
  "bike_same_endpoints_straight_m":direct,"bike_road_distance_m":road,"bike_detour_ratio":ratio,
  "field_verified":False,"official_cycleway_overlap_ratio":None,
  "cycleway_status":"공식 선형 미확보","requires_detour_audit":isinstance(before,(int,float)) and isinstance(after,(int,float)) and before-after>60}
def score_ranks(rows):
 out=[]
 for r in rows:
  out.append({**r,"demand_rank":1+sum(x["nearby_rentals_1000m"]>r["nearby_rentals_1000m"] for x in rows),
   "connection_rank":1+sum(x["connection_demand"]>r["connection_demand"] for x in rows)})
 return out

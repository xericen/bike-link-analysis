"""Offline descriptive analyses. Refuses overwrite; never changes operational scores."""
import csv,json,sqlite3,time
from datetime import datetime,timezone
from pathlib import Path
from collections import Counter
from shapely.geometry import Point
from backend.research import usage_discovery as d,method_validation as m
from backend.services import planning

OUT=m.ROOT/"docs/usage-discovery-20261125-v1"
def save(name,value):
    path=OUT/name
    if path.exists():raise FileExistsError(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False))

def sql_rows(con,city,start,end):
    return con.execute("""SELECT station_id,date,CASE WHEN hour>=7 AND hour<10 THEN 'morning' ELSE 'evening' END,
      SUM(rental_count),SUM(return_count) FROM station_usage
      WHERE region_id=? AND date BETWEEN ? AND ? AND ((hour>=7 AND hour<10) OR (hour>=17 AND hour<20))
      GROUP BY date,station_id,CASE WHEN hour>=7 AND hour<10 THEN 'morning' ELSE 'evening' END ORDER BY date,station_id,3""",(city,start,end))

def sources():
    paths=[Path(d.__file__),Path(__file__),m.ROOT/"data/reference/individual_scopes.json",
           m.ROOT/"docs/station-bottleneck-20261125-v1/registered-thresholds.json"]
    for c in m.CITIES:
        paths += [m.ROOT/"data/individual"/c/n for n in ("analysis.sqlite","stations.csv","sources.json")]
        paths += [m.ROOT/"data/processed"/("planning_boundary_"+c+".json")]
    old=json.loads((m.ROOT/"docs/station-protocol-20261124-v1/inputs.json").read_text())
    result={}
    for path in paths:
        st=path.stat();rel=str(path.relative_to(m.ROOT));cached=old.get(rel,{})
        if path.suffix==".sqlite":
            assert (st.st_size,st.st_mtime_ns)==(cached["size"],cached["mtime_ns"])
            digest=cached["sha256"];proof="prior full SHA; unchanged size/mtime"
        else:digest=m.sha(path);proof="fresh SHA"
        result[rel]={"size":st.st_size,"mtime_ns":st.st_mtime_ns,"sha256":digest,"proof":proof}
    return result

def run():
    manifest=sources();scopes=json.loads((m.ROOT/"data/reference/individual_scopes.json").read_text())["cities"]
    thresholds=json.loads((m.ROOT/"docs/station-bottleneck-20261125-v1/registered-thresholds.json").read_text())
    protocol={"created_at":datetime.now(timezone.utc).isoformat(),"windows":d.WINDOWS,"minimum_days":d.MIN_DAYS,
      "minimum_window_events":d.MIN_EVENTS,"direction_persistence":d.PERSISTENCE,"zero_days_in_denominator":True,
      "month_rule":"same direction / all observed months; require >=2 months to label repeated-months",
      "bands_m":d.BANDS,"scope_rule":"all common December2025; individual full available periods",
      "study_type":"descriptive exploration of previously examined data; not independent holdout",
      "pair_rule":"unordered pairs within1000m, actual positive rentals and valid in-boundary coordinates; shared stations, no causal inference",
      "variants":[{"id":"legacy_equal_observed_p25","status":"registered only; no December performance evaluation",
                   "minimum_existing_distance_by_city":thresholds,"candidate_grid_m":500,"score":"unchanged legacy equal"},
                  {"id":"anchor_template125","status":"registered only; second and final variant, no performance evaluation",
                   "definition":"125m fixed lattice inside observed boundary and <=300m of official anchor; existing station clearance >300m; observed nonself rental demand within1km or facility support",
                   "score":"unchanged legacy equal features on this pool; lexicographic cell ID ties"}],
      "evaluation_rule":"preserve prior one-use future holdout reservation; no unused period identified; do not evaluate these variants on December",
      "operational_update":False}
    save("protocol.json",protocol);save("inputs.json",manifest)
    report={"built_at":datetime.now(timezone.utc).isoformat(),"available":True,"operational_update":False,"cities":{}}
    audit={}
    for city in m.CITIES:
        folder=m.ROOT/"data/individual"/city
        boundary,_=planning.boundaries(city)
        records=list(csv.DictReader((folder/"stations.csv").open()))
        stations={};excluded=Counter()
        for row in records:
            sid=row["station_id"]
            try:lat,lon=float(row["latitude"]),float(row["longitude"])
            except (ValueError,TypeError):excluded["missing_coordinates"]+=1;continue
            if not(-90<=lat<=90 and -180<=lon<=180) or not boundary.covers(Point(*m.PROJECT(lon,lat))):
                excluded["invalid_or_outside_boundary"]+=1;continue
            if sid in stations:raise ValueError("duplicate master ID")
            stations[sid]={"station_id":sid,"station_name":row["station_name"],"latitude":lat,"longitude":lon}
        with sqlite3.connect("file:"+str(folder/"analysis.sqlite")+"?mode=ro",uri=True) as con:
            for scope in ("common","individual"):
                start,end=(m.START,m.END) if scope=="common" else (scopes[city]["start"],scopes[city]["end"])
                print(city,scope,"read aggregate",flush=True);tick=time.perf_counter()
                days=[r[0] for r in con.execute("SELECT DISTINCT date FROM od_daily WHERE region_id=? AND date BETWEEN ? AND ? ORDER BY date",(city,start,end))]
                # Dates where no OD is observed are not silently treated as zero observation.
                rental_rows=con.execute("SELECT station_id,SUM(rental_count) FROM station_usage WHERE region_id=? AND date BETWEEN ? AND ? GROUP BY station_id",(city,start,end)).fetchall()
                rentals={sid:int(n or 0) for sid,n in rental_rows}
                station_usage_total=sum(rentals.values())
                od_total=int(con.execute("SELECT SUM(trip_count) FROM od_daily WHERE region_id=? AND date BETWEEN ? AND ?",(city,start,end)).fetchone()[0] or 0)
                assert station_usage_total==od_total,(city,scope,station_usage_total,od_total)
                result=d.imbalance(sql_rows(con,city,start,end),stations,days)
                pair=d.neighbors(list(stations.values()),rentals,len(days))
                # Independent plain-SQL source window totals vs all valid+excluded processed events.
                direct=con.execute("""SELECT SUM(rental_count),SUM(return_count) FROM station_usage WHERE region_id=? AND date BETWEEN ? AND ?
                    AND ((hour>=7 AND hour<10) OR (hour>=17 AND hour<20))""",(city,start,end)).fetchone()
                observed_r=sum(r["rental_count"] for r in result["station_windows"])+result["excluded_location_events"].get("rental_count",0)
                observed_q=sum(r["return_count"] for r in result["station_windows"])+result["excluded_location_events"].get("return_count",0)
                assert (observed_r,observed_q)==tuple(int(x or 0) for x in direct)
                value={"city":city,"scope":scope,"period_start":start,"period_end":end,"observed_days":len(days),
                       "raw_trips":od_total,"located_master":len(stations),"excluded_master":dict(excluded),
                       "imbalance":result,"neighbors":pair,"seconds":time.perf_counter()-tick}
                save(city+"-"+scope+".json",value)
                # Keep endpoint payload small; full station/month evidence lives in raw artifacts.
                report["cities"][city+"-"+scope]={**value,"imbalance":{k:v for k,v in result.items() if k!="station_windows"}}
                audit[city+"-"+scope]={"source_rentals":station_usage_total,"od_total":od_total,
                   "source_window_rentals":observed_r,"source_window_returns":observed_q,"passed":True}
                print(city,scope,"done",round(time.perf_counter()-tick,1),flush=True)
    for rel,rec in manifest.items():
        st=(m.ROOT/rel).stat();assert(st.st_size,st.st_mtime_ns)==(rec["size"],rec["mtime_ns"]),rel
    save("summary.json",report)
    artifacts={p.name:m.sha(p) for p in OUT.glob("*.json")}
    save("audit.json",{"passed":True,"scopes":audit,"artifacts":artifacts,"operational_update":False})
    print("passed",len(audit),flush=True)
if __name__=="__main__":run()

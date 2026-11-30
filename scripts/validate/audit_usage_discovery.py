"""Independent scalar/SQL audit; does not invoke discovery calculation functions."""
import csv,json,math,sqlite3
from pathlib import Path
import numpy as np
from shapely.geometry import Point
from backend.research import method_validation as m
from backend.services import planning
OUT=m.ROOT/"docs/usage-discovery-20261125-v1"

def run():
    result=json.loads((OUT/"summary.json").read_text());checks=0;sqlcases=0
    for key,c in result["cities"].items():
        city=c["city"];start,end=c["period_start"],c["period_end"];days=c["observed_days"]
        raw=json.loads((OUT/(key+".json")).read_text())
        for row in raw["imbalance"]["station_windows"]:
            assert row["net_outflow"]==row["rental_count"]-row["return_count"]
            assert sum(x["rental_count"] for x in row["monthly"])==row["rental_count"]
            assert sum(x["return_count"] for x in row["monthly"])==row["return_count"]
            assert row["same_direction_days"]<=row["active_days"]<=days
            assert math.isclose(row["direction_persistence"],row["same_direction_days"]/days)
            assert row["persistent"]==bool(days>=7 and row["rental_count"]+row["return_count"]>=30 and row["net_outflow"] and row["same_direction_days"]>=.75*days)
            assert row["repeated_months"]==bool(days>=7 and row["rental_count"]+row["return_count"]>=30 and row["observed_months"]>1 and row["same_direction_months"]>=.75*row["observed_months"])
            checks+=1
        folder=m.ROOT/"data/individual"/city
        with sqlite3.connect("file:"+str(folder/"analysis.sqlite")+"?mode=ro",uri=True) as con:
            rentals=dict(con.execute("SELECT station_id,SUM(rental_count) FROM station_usage WHERE region_id=? AND date BETWEEN ? AND ? GROUP BY station_id",(city,start,end)))
            for group in c["imbalance"]["groups"]:
                if not group["top"]:continue
                s=group["top"][0];lo,hi=(7,10) if group["window"]=="morning" else (17,20)
                dates=con.execute("""SELECT date,SUM(rental_count),SUM(return_count) FROM station_usage WHERE region_id=? AND station_id=? AND date BETWEEN ? AND ? AND hour>=? AND hour<? GROUP BY date""",(city,s["station_id"],start,end,lo,hi)).fetchall()
                assert sum(int(v[1]) for v in dates)==s["rental_count"]
                assert sum(int(v[2]) for v in dates)==s["return_count"]
                same=sum((int(r)-int(q))*s["net_outflow"]>0 for _,r,q in dates)
                assert same==s["same_direction_days"]
                sqlcases+=1
        boundary,_=planning.boundaries(city);stations=[]
        for s in csv.DictReader((folder/"stations.csv").open()):
            try:lat,lon=float(s["latitude"]),float(s["longitude"])
            except (ValueError,TypeError):continue
            if -90<=lat<=90 and -180<=lon<=180 and boundary.covers(Point(*m.PROJECT(lon,lat))) and rentals.get(s["station_id"],0)>0:
                stations.append((s["station_id"],lat,lon))
        coords=np.radians([[s[1],s[2]] for s in stations]);counts=[0]*4;values=[[] for _ in range(4)];nearest=[]
        bounds=((0,100),(100,300),(300,500),(500,1000))
        for i,s in enumerate(stations):
            lat1,lon1=coords[i];dl=coords[:,0]-lat1;dn=coords[:,1]-lon1
            h=np.sin(dl/2)**2+np.cos(lat1)*np.cos(coords[:,0])*np.sin(dn/2)**2
            distance=2*6371008.8*np.arcsin(np.sqrt(np.clip(h,0,1)));distance[i]=np.inf
            nearest.append(float(distance.min()))
            for j in range(i+1,len(stations)):
                for k,(lo,hi) in enumerate(bounds):
                    if lo<=distance[j]<hi:
                        counts[k]+=1;values[k].append((rentals[s[0]]+rentals[stations[j][0]])/days);break
        for k,row in enumerate(c["neighbors"]["pair_bands"]):
            assert row["pair_count"]==counts[k]
            assert row["combined_daily_rentals"]["n"]==counts[k]
            if counts[k]:assert math.isclose(row["combined_daily_rentals"]["median"],float(np.median(values[k])))
        assert math.isclose(c["neighbors"]["nearest_other_m"]["median"],float(np.median(nearest)),rel_tol=1e-8)
        print(key,"audited",len(stations),counts,flush=True)
    out={"passed":True,"station_window_checks":checks,"direct_sql_cases":sqlcases,"pair_scopes":len(result["cities"]),
         "audit_code_sha256":m.sha(Path(__file__)),"artifacts":{p.name:m.sha(p) for p in OUT.glob("*.json")}}
    path=OUT/"independent-audit.json"
    if path.exists():raise FileExistsError(path)
    path.write_text(json.dumps(out,ensure_ascii=False,indent=2));print(json.dumps({k:v for k,v in out.items() if k!="artifacts"}))
if __name__=="__main__":run()

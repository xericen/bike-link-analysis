"""Independent original-function rank checks and scalar aggregation of archived raw diagnostics."""
import json,math
import numpy as np
from backend.research import method_validation as m,recovery_evaluation as e
from scripts.validate.build_station_protocol import save
OUT=m.ROOT/"docs/station-bottleneck-20261125-v1"
def run():
    summary=json.loads((OUT/"summary.json").read_text());tested=0
    for ci,city in enumerate(m.CITIES):
        raw=json.loads((OUT/(city+"-raw.json")).read_text())
        for kind in ("stratified","uniform"):
            rows=raw[kind];assert len(rows)==len({r["station_id"] for r in rows})==100
            totals=[sum(int(r["random_hits"][j]) for r in rows) for j in range(30)]
            reported=summary["cities"][city]["stratified_comparison" if kind=="stratified" else "comparison"][2]
            assert reported["totals"]==totals and reported["hits"]==sum(totals)/30
            for r in rows:
                a=r["methods"]["legacy_equal"]
                assert all(a["hit"+str(k)]==bool(a["best_rank"] and a["best_rank"]<=k) for k in (10,20,30))
                if r["diagnostic"]:
                    d=r["diagnostic"];assert d["nearest_candidate_rank_percent"]==100*d["nearest_candidate_rank"]/d["pool_size"]
                    assert d["nearest_candidate_distance_m"]<=300
                    assert all(0<=v<=1 for v in d["feature_percentiles"].values())
        boundary,stations,facilities,districts,anchors,od,info=e.load(city,m.START,m.END)
        baseline=m.baseline_geometry(anchors,boundary,500);lookup={s["station_id"]:s for s in stations}
        # One generated and one uniform case per city, selected by fixed ID order, not rank outcome.
        generated=[r for r in raw["stratified"] if r["diagnostic"]]
        checks=[("stratified",generated[0]),("uniform",raw["uniform"][0])]
        for kind,row in checks:
            retained,_=m.retain_training(stations,od,[row["station_id"]])
            candidates,_=m.grid_candidates(boundary,baseline,retained,facilities,districts,use_population=city!="sejong")
            a=row["methods"]["legacy_equal"]
            assert a["candidate_count"]==len(candidates)
            target=lookup[row["station_id"]];point=np.asarray(m.PROJECT(target["longitude"],target["latitude"]))
            distances=[float(np.linalg.norm(np.asarray(m.PROJECT(c["longitude"],c["latitude"]))-point)) for c in candidates]
            good=[i+1 for i,d in enumerate(distances) if d<=300]
            assert a["best_rank"]==(good[0] if good else None)
            if row["diagnostic"]:
                nearest=min(range(len(candidates)),key=lambda i:(distances[i],candidates[i]["site_id"]))
                d=row["diagnostic"];assert d["nearest_candidate_rank"]==nearest+1
                assert d["nearest_candidate_id"]==candidates[nearest]["site_id"]
                assert math.isclose(d["nearest_candidate_distance_m"],distances[nearest],abs_tol=1e-5)
            tested+=1
        # Pair count through independent blockwise vectorized Haversine; self and symmetric duplicates excluded.
        active=[s for s in stations if s.get("coordinate_valid") and s["rental_count"]>0 and boundary.covers(m.Point(*m.PROJECT(s["longitude"],s["latitude"])))]
        xy=np.radians([[s["latitude"],s["longitude"]] for s in active]);count=0;nearest=[]
        for i in range(len(xy)):
            dlat=xy[:,0]-xy[i,0];dlon=xy[:,1]-xy[i,1]
            ds=2*m.EARTH_M*np.arcsin(np.sqrt(np.clip(np.sin(dlat/2)**2+np.cos(xy[i,0])*np.cos(xy[:,0])*np.sin(dlon/2)**2,0,1)))
            count+=int((ds[i+1:]<300).sum());ds[i]=np.inf;nearest.append(float(ds.min()))
        reported=summary["cities"][city]["distances"]
        assert count==reported["pairs_under_300m"]
        assert np.quantile(nearest,.25)==np.float64(reported["nearest"]["p25"]) or math.isclose(np.quantile(nearest,.25),reported["nearest"]["p25"],abs_tol=1e-6)
        print(city,"independent ranks/pairs passed",flush=True)
    save(OUT/"independent-audit.json",{"passed":True,"original_function_cases":tested,"raw_rows_checked":600,
      "all_three_city_pair_counts_independent":True,"audit_code_sha256":m.sha(__file__),"operational_update":False})
if __name__=="__main__":run()

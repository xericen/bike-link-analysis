"""Independent row arithmetic, same-pool random expectation, rank correlation and geography audit."""
import csv,json,math,sqlite3
from pathlib import Path
import numpy as np
from scipy.stats import rankdata
from sklearn.neighbors import BallTree
from backend.research import method_validation as m

OUT=m.ROOT/"docs/station-protocol-20261124-v1"
def run():
    summary=json.loads((OUT/"summary.json").read_text())
    protocol=json.loads((OUT/"protocol.json").read_text())
    checked=0;artifacts={};masters={}
    for key,value in summary["cities"].items():
        city,scope=value["city"],value["scope"]
        rawpath=OUT/(key+".json");samplepath=OUT/(key+"-sample.json")
        raw=json.loads(rawpath.read_text());sample=json.loads(samplepath.read_text())
        artifacts[rawpath.name]=m.sha(rawpath);artifacts[samplepath.name]=m.sha(samplepath)
        assert raw["evaluation"]==value["evaluation"]
        rows=raw["rows"];n=len(rows)
        assert n==100 and len({r["station_id"] for r in rows})==n
        assert {r["station_id"] for r in rows}=={r["station_id"] for r in sample["targets"]}
        assert not {r["station_id"] for r in rows}&set(protocol["excluded_ids"][city])
        target_counts={r["station_id"]:r["observed_rentals"] for r in sample["targets"]}
        for row in rows:
            assert row["observed_rentals"]==target_counts[row["station_id"]]
            a=row["audit"]
            assert a["source_trips"]==a["retained_trips"]+a["removed_trips"]
            assert a["hidden_rental_feature"]==a["hidden_return_feature"]==0
            for method,v in row["methods"].items():
                size=v["candidate_count"];good=v["candidate_near_target_count"];rank=v["best_rank"]
                assert 0<=good<=size
                assert bool(good)==v["candidate_generated"]
                assert (rank is None)==(good==0)
                if rank is not None:assert 1<=rank<=size
                for k in (10,20):
                    assert v["hit"+str(k)]==bool(rank and rank<=k)
                    count=min(k,size)
                    prob=1. if size-good<count else 1-math.prod((size-good-j)/(size-j) for j in range(count)) if size and good else 0.
                    assert math.isclose(v["random_hit"+str(k)],prob,abs_tol=2e-12)
                    checked+=1
        for method,values in value["evaluation"]["methods"].items():
            assert values["n"]==n
            for k in (10,20):
                assert values["hits"+str(k)]==sum(r["methods"][method]["hit"+str(k)] for r in rows)
                assert math.isclose(values["random_expected_hits"+str(k)],sum(r["methods"][method]["random_hit"+str(k)] for r in rows),abs_tol=2e-10)
        for feature,values in value["evaluation"]["correlations"].items():
            usable=[r for r in rows if r["conditional_features"][feature] is not None]
            assert len(usable)==values["n"] and values["p_value"] is None
            x=np.array([r["conditional_features"][feature] for r in usable])
            y=np.array([r["observed_rentals"] for r in usable])
            expected=float(np.corrcoef(rankdata(x),rankdata(y))[0,1]) if len(x)>=3 and np.ptp(x)>0 and np.ptp(y)>0 else None
            assert values["spearman"] is None if expected is None else math.isclose(values["spearman"],expected,abs_tol=1e-12)
        if city not in masters:
            from backend.analysis.transit import valid_point
            with (m.ROOT/"data/individual"/city/"stations.csv").open() as f:
                masters[city]=[s for s in csv.DictReader(f) if valid_point(s["latitude"],s["longitude"])]
        master=masters[city]
        points=np.radians([[float(s["latitude"]),float(s["longitude"])] for s in master])
        tree=BallTree(points,metric="haversine");dist,idx=tree.query(points,k=2)
        nearest=np.array([next(d for d,j in zip(ds,js) if j!=i)*m.EARTH_M for i,(ds,js) in enumerate(zip(dist,idx))])
        with sqlite3.connect("file:"+str(m.ROOT/"data/individual"/city/"analysis.sqlite")+"?mode=ro",uri=True) as connection:
            positive={sid for sid,total in connection.execute("SELECT station_id,SUM(rental_count) FROM station_usage WHERE region_id=? AND date BETWEEN ? AND ? GROUP BY station_id HAVING SUM(rental_count)>0",(city,value["period_start"],value["period_end"]))}
        from backend.services.planning import boundaries
        boundary=boundaries(city)[0]
        from shapely.geometry import Point
        active=[i for i,s in enumerate(master) if s["station_id"] in positive and boundary.covers(Point(*m.PROJECT(float(s["longitude"]),float(s["latitude"]))))]
        actual=value["distances"]["active_in_boundary"]
        assert len(active)==actual["nearest_other_station_m"]["n"]
        assert math.isclose(float(np.median(nearest[active])),actual["nearest_other_station_m"]["median"],abs_tol=1e-6)
        assert int((nearest[active]<=300).sum())==actual["other_within_m"]["300"]
    result={"passed":True,"row_method_metric_checks":checked,"cases":sum(v["evaluation"]["n"] for v in summary["cities"].values()),
            "independent_distance_source":"read-only station_usage + fixed master; self-excluded nearest neighbor",
            "independent_correlation":"Pearson of average ranks; no p-value",
            "artifacts":artifacts,"audit_code_sha256":m.sha(__file__)}
    target=OUT/"independent-audit.json"
    if target.exists():raise FileExistsError(target)
    target.write_text(json.dumps(result,ensure_ascii=False,indent=2))
    print(json.dumps({k:v for k,v in result.items() if k!="artifacts"},ensure_ascii=False))
if __name__=="__main__":run()

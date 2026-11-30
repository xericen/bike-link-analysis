"""Build six fixed-scope single-station evaluations, never touch production inputs."""
import json,hashlib,time
from pathlib import Path
from datetime import datetime,timezone
import numpy as np
from scipy.stats import rankdata
from backend.research import station_protocol as p,method_validation as m,recovery_evaluation as e

OUT=m.ROOT/"docs/station-protocol-20261124-v1"
def save(path,data):
    if path.exists():raise FileExistsError("Preserve earlier evidence: "+str(path))
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False))

def previous_ids(city):
    paths=[m.FILE,m.ROOT/"data/reference/method_validation_followup_202512.json"]
    paths += [m.ROOT/"docs"/folder/(city+".json") for folder in
              ("recovery-evaluation-20261123","recovery-breadth-20261123","recovery-individual-20261123")]
    found=set();used={}
    def visit(value):
        if isinstance(value,list):
            for x in value:visit(x)
        elif isinstance(value,dict):
            for key,v in value.items():
                if key in ("hidden_ids","target_ids") and isinstance(v,list):
                    found.update(x for x in v if isinstance(x,str))
                elif key=="targets" and isinstance(v,list):
                    found.update(x["station_id"] for x in v if isinstance(x,dict) and "station_id" in x)
                else:visit(v)
    for path in paths:
        if not path.exists():continue
        value=json.loads(path.read_text())
        if "cities" in value:value=value["cities"].get(city,{})
        visit(value);used[str(path.relative_to(m.ROOT))]=m.sha(path)
    return found,used

def inputs_manifest(prior_paths):
    manifest={}
    previous=json.loads((m.ROOT/"docs/recovery-individual-20261123/inputs.json").read_text())
    paths=[Path(p.__file__),Path(__file__),Path(e.__file__),Path(m.__file__),m.ROOT/"data/reference/individual_scopes.json"]
    paths += [m.ROOT/name for name in prior_paths]
    for city in m.CITIES:
        folder=m.ROOT/"data/individual"/city
        paths += [folder/n for n in ("analysis.sqlite","stations.csv","transit_anchors.csv","sources.json")]
        paths += [m.ROOT/"data/processed"/f"planning_{kind}_{city}.json" for kind in ("boundary","facilities")]
    paths += [m.ROOT/"data/processed/planning_population.json"]
    for path in paths:
        rel=str(path.relative_to(m.ROOT));st=path.stat();old=previous.get(rel)
        if path.suffix==".sqlite" and old and (st.st_size,st.st_mtime_ns)==(old["size"],old["mtime_ns"]):
            digest=old["sha256"];proof="previous full SHA256; size/mtime unchanged"
        else:
            h=hashlib.sha256()
            with path.open("rb") as f:
                for part in iter(lambda:f.read(8*1024*1024),b""):h.update(part)
            digest=h.hexdigest();proof="fresh SHA256"
        manifest[rel]={"sha256":digest,"size":st.st_size,"mtime_ns":st.st_mtime_ns,"proof":proof}
    return manifest

def correlation_rows(static,rows,city):
    # Reverse-engineered conditional score is disclosed separately from generated candidate ranks.
    return p.aggregate(rows,p.SEED+71)

def independent_check(static,graph,stations,od,target):
    rentals,returns,audit=p.remove_one(static,graph,target["station_id"])
    retained,truth=m.retain_training(stations,od,[target["station_id"]])
    truth={r["station_id"]:r for r in retained}
    for i,sid in enumerate(static["ids"]):
        assert rentals[i]==truth.get(sid,{}).get("rental_count",0)
        assert returns[i]==truth.get(sid,{}).get("return_count",0)
    assert audit["removed_trips"]==truth_removed(stations,od,target["station_id"])

def truth_removed(stations,od,sid):
    return sum(r["trip_count"] for r in od if r["origin_station_id"]==sid or r["destination_station_id"]==sid)

def run():
    scopes=json.loads((m.ROOT/"data/reference/individual_scopes.json").read_text())["cities"]
    exclusions={};proofs={}
    for city in m.CITIES:exclusions[city],found=previous_ids(city);proofs.update(found)
    protocol={"created_at":datetime.now(timezone.utc).isoformat(),"sample_n":p.SAMPLE_N,
        "sampling":"rental tercile x four centroid quadrants, equal allocation + refill; exclude prior masking targets",
        "seed":p.SEED,"methods":p.METHODS,"top_k":[10,20],"matching_radius_m":300,
        "descriptive_percentile":"top5% of varying-size eligible pool; never compared as equal top10 budget",
        "random":"exact uniform without-replacement hit probability for the same eligible pool",
        "bootstrap":{"block_m":2000,"replicates":p.BOOTSTRAPS,"interpretation":"conditional descriptive variation; masks share training data; not IID/generalization confidence"},
        "correlation":"Spearman of target-removed containing500m-cell score before eligibility gating vs observed rentals; no target inserted; no asymptotic p-value",
        "scope_rule":"all common December, each individual city full available period",
        "no_holdout_claim":"Existing periods and models previously examined. New masked IDs are excluded from prior trials, not a claim of wholly unseen data or causal validation.",
        "candidate_policy":"legacy original500m, dense125m; strict>300m vs diagnostic>50m separate, no method selection on these100.",
        "excluded_ids":{c:sorted(s) for c,s in exclusions.items()}}
    save(OUT/"protocol.json",protocol)
    manifest=inputs_manifest(proofs);save(OUT/"inputs.json",manifest)
    summaries={"built_at":datetime.now(timezone.utc).isoformat(),"cities":{}}
    total=0
    for ci,city in enumerate(m.CITIES):
        full=e.load(city,scopes[city]["start"],scopes[city]["end"])
        boundary,stations,facilities,districts,anchors=full[:5]
        print(city,"prepare fixed geometry",flush=True)
        static=p.prepare(boundary,stations,facilities,districts,anchors,city)
        for si,scope in enumerate(("common","individual")):
            data=e.load(city,m.START,m.END) if scope=="common" else full
            info=data[-1];stations=data[1];od=data[5]
            graph=p.od_index(static,od)
            ids={s["station_id"] for s in stations if s.get("coordinate_valid") and s["rental_count"]>0 and boundary.covers(m.Point(*m.PROJECT(s["longitude"],s["latitude"])))}
            distances=p.distance_audit(static,ids)
            targets,sampling=p.sample(stations,boundary,exclusions[city],p.SEED+ci+si*100)
            assert len(targets)==min(100,sampling["eligible"])
            assert not set(s["station_id"] for s in targets)&exclusions[city]
            save(OUT/(city+"-"+scope+"-sample.json"),{"period_start":info["start"],"period_end":info["end"],
                 "sampling":sampling,"targets":[{"station_id":s["station_id"],"observed_rentals":s["rental_count"]} for s in targets]})
            rows=[];start=time.perf_counter()
            for j,target in enumerate(targets):
                row=p.evaluate(static,graph,target,city);rows.append(row)
                assert row["audit"]["source_trips"]==row["audit"]["retained_trips"]+row["audit"]["removed_trips"]
                if j<3:
                    independent_check(static,graph,stations,od,target)
                    retained,_=m.retain_training(stations,od,[target["station_id"]])
                    reference,_=m.grid_candidates(boundary,m.baseline_geometry(anchors,boundary,500),retained,facilities,districts,use_population=city!="sejong")
                    for k in (10,20):
                        hits=m.geographic_matches([target],reference[:k])["hits"]
                        assert row["methods"]["legacy_equal"]["hit"+str(k)]==bool(hits),(city,scope,"legacy parity",k)

                if (j+1)%20==0:print(city,scope,j+1,"/100",round(time.perf_counter()-start,1),flush=True)
            result=p.aggregate(rows,p.SEED+ci+si*100)
            # Independently recompute count summaries from row-level evidence.
            for method in p.METHODS:
                assert result["methods"][method]["hits10"]==sum(r["methods"][method]["best_rank"] is not None and r["methods"][method]["best_rank"]<=10 for r in rows)
                assert result["methods"][method]["generated"]==sum(r["methods"][method]["candidate_generated"] for r in rows)
            value={"city":city,"scope":scope,"period_start":info["start"],"period_end":info["end"],
                   "info":info,"sampling":sampling,"distances":distances,"evaluation":result,
                   "limitations":["Current fixed coordinates/anchors/facilities are not verified historical installation conditions.",
                     "Sample excludes prior masks and is stratified, not a simple random population sample.",
                     "LOO rankings share training data;2km block intervals are descriptive conditional variation.",
                     "Conditional score at given coordinates is not a generated candidate rank; score-demand association does not prove siting value.",
                     "Top5% uses variable candidate budgets; primary fixed budgets are Top10/20.",
                     "BRT monthly boardings unavailable; coordinates remain valid inputs and no missing demand is imputed."],
                   "seconds":time.perf_counter()-start}
            save(OUT/(city+"-"+scope+".json"),{**value,"rows":rows})
            summaries["cities"][city+"-"+scope]=value;total+=len(rows)
            print(city,scope,"done",len(rows),flush=True)
    for rel,v in manifest.items():
        st=(m.ROOT/rel).stat()
        assert (st.st_size,st.st_mtime_ns)==(v["size"],v["mtime_ns"]),("input changed",rel)
    save(OUT/"summary.json",summaries)
    save(OUT/"audit.json",{"passed":True,"loo_cases":total,"methods":len(p.METHODS),
         "independent_full_od_checks":min(3,p.SAMPLE_N)*6,
         "input_metadata_unchanged":True,"operational_update":False,
         "artifacts":{name:m.sha(OUT/name) for name in ("protocol.json","inputs.json","summary.json")}})
    return summaries
if __name__=="__main__":run()

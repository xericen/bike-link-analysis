"""Frozen single-station masking and conditional-location scoring, entirely offline."""
import math
from collections import defaultdict
import numpy as np
from scipy.sparse import csr_matrix
from scipy.spatial import cKDTree
from scipy.stats import rankdata,spearmanr
import shapely
from shapely.geometry import Point,box
from sklearn.neighbors import BallTree
from backend.research import method_validation as m

SAMPLE_N=100
BOOTSTRAPS=1000
METHODS=("legacy_equal","legacy_demand","legacy_adjacent","dense_kde","dense_kde_diag50")
POOL_FOR={"legacy_equal":"legacy","legacy_demand":"legacy","legacy_adjacent":"legacy","dense_kde":"dense","dense_kde_diag50":"dense50"}
SEED=20261124

def quantiles(values):
    a=np.asarray(values,dtype=float)
    a=a[np.isfinite(a)]
    return {"n":len(a),"min":float(a.min()) if len(a) else None,
            "p10":float(np.quantile(a,.1)) if len(a) else None,
            "p25":float(np.quantile(a,.25)) if len(a) else None,
            "median":float(np.median(a)) if len(a) else None,
            "p75":float(np.quantile(a,.75)) if len(a) else None,
            "p90":float(np.quantile(a,.9)) if len(a) else None,
            "max":float(a.max()) if len(a) else None}

def incidence(points,station_points,radius,kernel=False):
    tree=BallTree(np.radians(station_points),metric="haversine")
    ids,dist=tree.query_radius(np.radians(points),r=radius/m.EARTH_M,return_distance=True)
    sizes=np.array([len(a) for a in ids],dtype=int)
    ri=np.repeat(np.arange(len(points)),sizes)
    ci=np.concatenate(ids).astype(int) if sizes.sum() else np.array([],dtype=int)
    ds=np.concatenate(dist)*m.EARTH_M if sizes.sum() else np.array([],dtype=float)
    weights=np.exp(-.5*(ds/300)**2) if kernel else np.ones(len(ci))
    return csr_matrix((weights,(ri,ci)),shape=(len(points),len(station_points)))

def prepare(boundary,stations,facilities,districts,anchors,city):
    located=[s for s in stations if s.get("coordinate_valid")]
    ids=[s["station_id"] for s in located]
    if len(ids)!=len(set(ids)) or len(ids)<2:raise ValueError("Unique located station IDs required")
    points=np.array([[s["latitude"],s["longitude"]] for s in located],dtype=float)
    tree=BallTree(np.radians(points),metric="haversine")
    distance,indices=tree.query(np.radians(points),k=2)
    other=np.where(indices[:,0]==np.arange(len(ids)),distance[:,1],distance[:,0])*m.EARTH_M
    anchor_tree=BallTree(np.radians([[float(a["lat"]),float(a["lon"])] for a in anchors]),metric="haversine")
    anchor_distance=anchor_tree.query(np.radians(points),k=1)[0][:,0]*m.EARTH_M
    static={"located":located,"ids":ids,"index":{sid:i for i,sid in enumerate(ids)},"points":points,
            "other_distance":other,"anchor_distance":anchor_distance,
            "blocks":np.floor(np.array([m.PROJECT(s["longitude"],s["latitude"]) for s in located])/2000).astype(int).tolist()}
    baseline=m.baseline_geometry(anchors,boundary,500)
    ftree=cKDTree([m.PROJECT(f["lon"],f["lat"]) for f in facilities]) if facilities else None
    pools={}
    x0,y0,x1,y1=boundary.bounds
    xy=[];pop=[];gap=[];cell_index={};legacy_ids=[]
    for x in range(int(x0//500)*500,int(x1)+500,500):
        for y in range(int(y0//500)*500,int(y1)+500,500):
            cell=box(x,y,x+500,y+500).intersection(boundary)
            if cell.is_empty or cell.area<62500:continue
            centre=cell.representative_point()
            district=next((d for d in districts if d["geometry"].covers(centre)),None)
            density=district.get("population_density_km2") if district else None
            if district is None or city!="sejong" and density is None:continue
            legacy_ids.append(f"grid-{x}-{y}")
            cell_index[(x,y)]=len(xy)
            xy.append((centre.x,centre.y));pop.append(density or 0)
            gap.append(cell.difference(baseline).area/cell.area)
    xs=np.arange(int(x0//125)*125+62.5,x1,125);ys=np.arange(int(y0//125)*125+62.5,y1,125)
    xx,yy=np.meshgrid(xs,ys,indexing="ij")
    dense=np.column_stack((xx.ravel(),yy.ravel()))
    dense=dense[shapely.covers(boundary,shapely.points(dense))]
    for name,coords in (("legacy",np.asarray(xy)),("dense",dense)):
        lon,lat=m.UNPROJECT(coords[:,0],coords[:,1]);candidate_points=np.column_stack((lat,lon))
        nd,ni=tree.query(np.radians(candidate_points),k=2)
        pools[name]={"xy":coords,"points":candidate_points,
                     "sort_ids":np.asarray(legacy_ids if name=="legacy" else [f"dense-{i:08d}" for i in range(len(coords))]),
                     "nearest_distances":nd*m.EARTH_M,"nearest_indices":ni,
                     "demand_matrix":incidence(candidate_points,points,1000),
                     "kde_matrix":incidence(candidate_points,points,1000,True),
                     "facilities":ftree.query_ball_point(coords,500,return_length=True).astype(float) if ftree else np.zeros(len(coords)),
                     "population":np.asarray(pop) if name=="legacy" else None,
                     "gap":np.asarray(gap) if name=="legacy" else None}
    # Query coordinates are used only for conditional-location scoring, never added to candidates.
    query_xy=np.array([m.PROJECT(s["longitude"],s["latitude"]) for s in located])
    static["query_demand"]=incidence(points,points,1000)
    static["query_kde"]=incidence(points,points,1000,True)
    static["query_facility"]=ftree.query_ball_point(query_xy,500,return_length=True).astype(float) if ftree else np.zeros(len(points))
    static["query_cell"]=np.array([cell_index.get((int(x//500)*500,int(y//500)*500),-1) for x,y in query_xy])
    static["query_population"]=np.array([next((d.get("population_density_km2") or 0 for d in districts if d["geometry"].covers(Point(*p))),0) for p in query_xy])
    static["pools"]=pools
    return static

def distance_audit(static,active_ids):
    ix=[i for i,sid in enumerate(static["ids"]) if sid in active_ids]
    def summarize(indices):
        other=static["other_distance"][indices];anchor=static["anchor_distance"][indices]
        return {"nearest_other_station_m":quantiles(other),"nearest_anchor_m":quantiles(anchor),
                "other_within_m":{str(r):int((other<=r).sum()) for r in (50,100,300,500)},
                "anchor_within_m":{str(r):int((anchor<=r).sum()) for r in (300,500,800,1500)}}
    return {"located_master":summarize(np.arange(len(static["ids"]))),"active_in_boundary":summarize(ix),
            "note":"Observed reference-location distributions, not proof of historical installation policy."}

def sample(stations,boundary,excluded,seed=SEED):
    eligible=[s for s in stations if s.get("coordinate_valid") and s["rental_count"]>0 and
              boundary.covers(Point(*m.PROJECT(s["longitude"],s["latitude"])))]
    excluded=set(excluded)
    eligible=[s for s in eligible if s["station_id"] not in excluded]
    eligible.sort(key=lambda s:(s["rental_count"],s["station_id"]))
    centre=boundary.centroid
    strata=defaultdict(list)
    for i,s in enumerate(eligible):
        x,y=m.PROJECT(s["longitude"],s["latitude"])
        strata[(min(2,3*i//max(1,len(eligible))),int(x>=centre.x)*2+int(y>=centre.y))].append(s)
    rng=np.random.default_rng(seed);n=min(SAMPLE_N,len(eligible));chosen=[]
    groups=[(k,v) for k,v in sorted(strata.items()) if v]
    for i,(key,group) in enumerate(groups):
        take=min(len(group),n//len(groups)+(i<n%len(groups)))
        chosen.extend(group[int(j)] for j in rng.choice(len(group),take,replace=False))
    selected={s["station_id"] for s in chosen}
    remaining=[s for s in eligible if s["station_id"] not in selected]
    if len(chosen)<n:
        chosen.extend(remaining[int(j)] for j in rng.choice(len(remaining),n-len(chosen),replace=False))
    chosen.sort(key=lambda s:s["station_id"])
    return chosen,{"eligible":len(eligible),"strata_count":len(groups),"seed":seed,
                   "excluded_previously_evaluated":len(excluded),"n":len(chosen),
                   "scheme":"rental tercile x 4 spatial sectors; equal allocation with small-stratum refill"}

def od_index(static,od):
    index=static["index"];rental=np.zeros(len(index));returns=np.zeros(len(index))
    incoming=defaultdict(list);outgoing=defaultdict(list);total=0
    for row in od:
        o,d,n=row["origin_station_id"],row["destination_station_id"],int(row["trip_count"]);total+=n
        if o in index:rental[index[o]]+=n
        if d in index:returns[index[d]]+=n
        incoming[d].append((o,n));outgoing[o].append((d,n))
    return {"rentals":rental,"returns":returns,"incoming":incoming,"outgoing":outgoing,"total":total}

def remove_one(static,graph,sid):
    hidden=static["index"][sid];rental=graph["rentals"].copy();returns=graph["returns"].copy()
    for o,n in graph["incoming"][sid]:
        if o!=sid and o in static["index"]:rental[static["index"][o]]-=n
    for d,n in graph["outgoing"][sid]:
        if d!=sid and d in static["index"]:returns[static["index"][d]]-=n
    self_count=sum(n for d,n in graph["outgoing"][sid] if d==sid)
    removed=sum(n for _,n in graph["incoming"][sid])+sum(n for _,n in graph["outgoing"][sid])-self_count
    rental[hidden]=returns[hidden]=0
    assert rental.min()>=0 and returns.min()>=0
    return rental,returns,{"hidden_station_id":sid,"source_trips":graph["total"],"removed_trips":removed,
                           "retained_trips":graph["total"]-removed,"hidden_rental_feature":0,"hidden_return_feature":0}

def pct(values):
    return (rankdata(values,method="average")-.5)/len(values) if len(values) else values

def query_pct(values,query):
    return float(((values<query).sum()+.5*(values==query).sum())/len(values)) if len(values) else None

def random_hit(size,good,k):
    k=min(k,size)
    if not size or not good:return 0.
    if size-good<k:return 1.
    return float(-np.expm1(sum(np.log1p(-good/(size-i)) for i in range(k))))

def evaluate(static,graph,target,city):
    sid=target["station_id"];hidden=static["index"][sid]
    rentals,returns,audit=remove_one(static,graph,sid)
    states={}
    for name,pool in static["pools"].items():
        nearest=np.where(pool["nearest_indices"][:,0]==hidden,pool["nearest_distances"][:,1],pool["nearest_distances"][:,0])
        demand=np.asarray(pool["demand_matrix"].dot(rentals)).ravel()
        kde=np.asarray(pool["kde_matrix"].dot(rentals)).ravel()
        support=(demand>0)|(pool["facilities"]>0)
        for alias,min_distance in (([("legacy",300)] if name=="legacy" else [("dense",300),("dense50",50)])):
            valid=(nearest>min_distance)&support
            indices=np.flatnonzero(valid)
            states[alias]={"indices":indices,"demand":demand[valid],"kde":kde[valid],"nearest":nearest[valid],
                           "facility":pool["facilities"][valid],"gap":pool["gap"][valid] if name=="legacy" else None,
                           "population":pool["population"][valid] if name=="legacy" else None,"pool":pool}
    rows={}
    point=np.asarray(m.PROJECT(target["longitude"],target["latitude"]))
    for method in METHODS:
        state=states[POOL_FOR[method]];ix=state["indices"];pool=state["pool"]
        if method=="legacy_equal":
            keys=([] if city=="sejong" else ["population"])+["facility","demand","gap"]
            score=sum((1/len(keys))*pct(state[k]) for k in keys)
        elif method=="legacy_adjacent":score=-state["nearest"]
        elif method=="legacy_demand":score=state["demand"]
        else:score=state["kde"]
        order=np.lexsort((pool["sort_ids"][ix],-score))
        ordered=ix[order];dist=np.linalg.norm(pool["xy"][ordered]-point,axis=1)
        good=np.flatnonzero(dist<=300)
        rank=int(good[0])+1 if len(good) else None
        size=len(ix)
        rows[method]={"candidate_count":size,"candidate_generated":bool(len(good)),
                      "best_rank":rank,"rank_fraction":rank/size if rank and size else None,
                      "hit10":bool(rank and rank<=10),"hit20":bool(rank and rank<=20),
                      "top5percent":bool(rank and rank<=math.ceil(.05*size)),
                      "nearest_top10_error_m":float(dist[:10].min()) if len(dist) else None,
                      "random_hit10":random_hit(size,len(good),10),"random_hit20":random_hit(size,len(good),20),
                      "candidate_near_target_count":len(good)}
    state=states["legacy"]
    demand=float(static["query_demand"].getrow(hidden).dot(rentals)[0])
    kde=float(static["query_kde"].getrow(hidden).dot(rentals)[0])
    query_cell=int(static["query_cell"][hidden])
    conditional=None
    if query_cell>=0:
        pool=state["pool"]
        query={"facility":pool["facilities"][query_cell],
               "demand":float(pool["demand_matrix"].getrow(query_cell).dot(rentals)[0]),
               "population":pool["population"][query_cell],"gap":pool["gap"][query_cell]}
        keys=([] if city=="sejong" else ["population"])+["facility","demand","gap"]
        features={k:query_pct(state[k],query[k]) for k in keys}
        conditional=sum((1/len(keys))*v for v in features.values()) if all(v is not None for v in features.values()) else None
    return {"station_id":sid,"station_name":target.get("station_name"),"observed_rentals":target["rental_count"],
            "block":static["blocks"][hidden],"methods":rows,"audit":audit,
            "conditional_features":{"combined_percentile":conditional,"nearby_rental1000":demand,
                                    "kde300":kde,"facilities500":float(query["facility"]),
                                    "candidate_eligibility_at_query":bool(static["other_distance"][hidden]>300),
                                    "note":"Legacy containing500m-cell score before candidate eligibility gate, normalized against valid candidates; no target inserted. Other demand/KDE/facility baselines query the held location only."}}

def correlation(x,y):
    if len(x)<3 or np.ptp(x)==0 or np.ptp(y)==0:return None
    return float(spearmanr(x,y).statistic)

def aggregate(rows,seed):
    blocks=defaultdict(list)
    for j,row in enumerate(rows):blocks[tuple(row["block"])].append(j)
    group=list(blocks.values());rng=np.random.default_rng(seed)
    samples=[np.concatenate([group[int(i)] for i in rng.integers(0,len(group),len(group))]) for _ in range(BOOTSTRAPS)] if group else []
    methods={}
    for name in METHODS:
        hits=np.array([r["methods"][name]["hit10"] for r in rows],dtype=float)
        bootstrap=[float(hits[ix].mean()) for ix in samples]
        methods[name]={"n":len(rows),"generated":sum(r["methods"][name]["candidate_generated"] for r in rows),
                       "hits10":int(hits.sum()),"hits20":sum(r["methods"][name]["hit20"] for r in rows),
                       "top5percent":sum(r["methods"][name]["top5percent"] for r in rows),
                       "random_expected_hits10":sum(r["methods"][name]["random_hit10"] for r in rows),
                       "random_expected_hits20":sum(r["methods"][name]["random_hit20"] for r in rows),
                       "hit10_interval":np.quantile(bootstrap,[.025,.975]).tolist() if bootstrap else None,
                       "rank_fraction":quantiles([r["methods"][name]["rank_fraction"] for r in rows if r["methods"][name]["rank_fraction"] is not None]),
                       "top10_error_m":quantiles([r["methods"][name]["nearest_top10_error_m"] for r in rows if r["methods"][name]["nearest_top10_error_m"] is not None])}
    correlations={}
    for key in ("combined_percentile","nearby_rental1000","kde300","facilities500"):
        valid=[i for i,r in enumerate(rows) if r["conditional_features"][key] is not None]
        subset=[rows[i] for i in valid]
        x=np.array([r["conditional_features"][key] for r in subset],dtype=float)
        y=np.log1p([r["observed_rentals"] for r in subset])
        estimate=correlation(x,y)
        positions={old:j for j,old in enumerate(valid)}
        draws=[]
        for ix in samples:
            selected=[positions[int(i)] for i in ix if int(i) in positions]
            value=correlation(x[selected],y[selected])
            if value is not None:draws.append(value)
        correlations[key]={"n":len(subset),"spearman":estimate,
                           "interval":np.quantile(draws,[.025,.975]).tolist() if draws else None,
                           "bootstrap_valid":len(draws),"p_value":None}
    return {"n":len(rows),"block_count":len(group),"bootstrap_replicates":BOOTSTRAPS,"bootstrap_seed":seed,
            "interval_note":"2km spatial block percentile bootstrap, conditional on this sample/reference data; not IID population or causal inference.",
            "methods":methods,"correlations":correlations}

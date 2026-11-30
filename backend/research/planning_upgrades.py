"""Experimental candidate pools and evidence-led ordering; never alters operational scores."""
import numpy as np
import shapely
from sklearn.neighbors import BallTree
from backend.research import station_protocol as p,method_validation as m
METHODS=("legacy300","observed_p25","anchor125")
def augment(static,boundary,districts,anchors,city):
    pool=static["pools"]["dense"]
    tree=BallTree(np.radians([[float(a["lat"]),float(a["lon"])] for a in anchors]),metric="haversine")
    anchor=tree.query(np.radians(pool["points"]),k=1)[0][:,0]*m.EARTH_M
    valid=anchor<=300
    density=np.zeros(len(anchor));district_valid=np.zeros(len(anchor),dtype=bool)
    for i in np.flatnonzero(valid):
        pt=m.Point(*pool["xy"][i])
        d=next((d for d in districts if d["geometry"].covers(pt)),None)
        if d is not None and (city=="sejong" or d.get("population_density_km2") is not None):
            district_valid[i]=True;density[i]=d.get("population_density_km2") or 0
    valid &= district_valid
    ix=np.flatnonzero(valid);xy=pool["xy"][ix]
    baseline=m.baseline_geometry(anchors,boundary,500)
    cells=shapely.intersection(shapely.box(xy[:,0]-62.5,xy[:,1]-62.5,xy[:,0]+62.5,xy[:,1]+62.5),boundary)
    gap=shapely.area(shapely.difference(cells,baseline))/shapely.area(cells)
    static["anchor_variant"]={"ix":ix,"population":density[ix],"gap":gap}
    return static
def evaluate(static,graph,target,city,threshold):
    rentals,returns,audit=p.remove_one(static,graph,target["station_id"]);hidden=static["index"][target["station_id"]]
    target_xy=np.asarray(m.PROJECT(target["longitude"],target["latitude"]));rows={}
    for name in METHODS:
        pool=static["pools"]["legacy" if name!="anchor125" else "dense"]
        subset=np.arange(len(pool["xy"])) if name!="anchor125" else static["anchor_variant"]["ix"]
        distance=np.where(pool["nearest_indices"][:,0]==hidden,pool["nearest_distances"][:,1],pool["nearest_distances"][:,0])[subset]
        demand=np.asarray(pool["demand_matrix"][subset].dot(rentals)).ravel()
        facilities=pool["facilities"][subset]
        spacing=threshold if name=="observed_p25" else 300.
        valid=(distance>spacing)&((demand>0)|(facilities>0))
        pos=np.flatnonzero(valid);ix=subset[pos];ids=pool["sort_ids"][ix]
        pop=pool["population"][ix] if name!="anchor125" else static["anchor_variant"]["population"][pos]
        gap=pool["gap"][ix] if name!="anchor125" else static["anchor_variant"]["gap"][pos]
        features=([pop] if city!="sejong" else [])+[facilities[pos],demand[pos],gap]
        score=sum((1/len(features))*p.pct(v) for v in features)
        order=np.lexsort((ids,-score))
        distances=np.linalg.norm(pool["xy"][ix]-target_xy,axis=1);good=distances<=300
        match=np.flatnonzero(good[order]);rank=int(match[0])+1 if len(match) else None
        rows[name]={"candidate_count":len(ix),"generated":bool(good.any()),"best_rank":rank,
          "hit10":bool(rank and rank<=10),"hit20":bool(rank and rank<=20),
          "random10":p.random_hit(len(ix),int(good.sum()),10),
          "demand_hit10":bool(good[np.lexsort((ids,-demand[pos]))[:10]].any()) if len(ix) else False,
          "top10_error_m":float(distances[order[:10]].min()) if len(ix) else None}
    return {"station_id":target["station_id"],"methods":rows,"audit":audit}
def aggregate(rows):
    return {name:{"n":len(rows),"generated":sum(r["methods"][name]["generated"] for r in rows),
      "hits10":sum(r["methods"][name]["hit10"] for r in rows),"hits20":sum(r["methods"][name]["hit20"] for r in rows),
      "random_expected10":sum(r["methods"][name]["random10"] for r in rows),
      "demand_hits10":sum(r["methods"][name]["demand_hit10"] for r in rows)} for name in METHODS}
def review_order(rows):
    """Robustness class -> month persistence -> model gain -> original rank. Not a new siting score."""
    def key(r):
        known=r.get("model_gain_minutes") is not None
        category=0 if known and r["model_gain_minutes"]>0 and isinstance(r.get("gain_5min"),(int,float)) and r["gain_5min"]>0 else 1 if known and r["model_gain_minutes"]>0 else 2 if known else 3
        return (category,-r.get("top10_fraction",0),-(r.get("model_gain_minutes") or 0),r["original_rank"])
    ordered=sorted(rows,key=key)
    return [{**r,"review_rank":i+1 if r.get("model_gain_minutes") is not None and r["model_gain_minutes"]>0 else None} for i,r in enumerate(ordered)]

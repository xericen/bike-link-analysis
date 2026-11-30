"""Diagnose the frozen baseline without changing its scores or selection rules."""
import hashlib,json,math
from pathlib import Path
import numpy as np
from sklearn.neighbors import BallTree
from backend.research import station_protocol as p,method_validation as m

SEED=20261125
def active(stations,boundary):
    return sorted([s for s in stations if s.get("coordinate_valid") and s["rental_count"]>0 and
        boundary.covers(m.Point(*m.PROJECT(s["longitude"],s["latitude"])))],key=lambda s:s["station_id"])
def uniform_sample(stations,boundary,seed):
    eligible=active(stations,boundary)
    indices=np.random.default_rng(seed).choice(len(eligible),min(100,len(eligible)),replace=False)
    return sorted([eligible[int(i)] for i in indices],key=lambda s:s["station_id"])
def distance_audit(stations):
    coords=np.radians([[s["latitude"],s["longitude"]] for s in stations]);n=len(coords)
    tree=BallTree(coords,metric="haversine")
    distances,indices=tree.query(coords,k=2)
    nearest=np.where(indices[:,0]==np.arange(n),distances[:,1],distances[:,0])*m.EARTH_M
    _,pairs=tree.query_radius(coords,r=300/m.EARTH_M,return_distance=True)
    close=sum(int((d*m.EARTH_M<300).sum())-1 for d in pairs)//2
    total=n*(n-1)//2
    return {"n":n,"unordered_pairs":total,"pairs_under_300m":close,"pair_ratio_under_300m":close/total if total else None,
      "nearest":p.quantiles(nearest),"nearest_under_300m":int((nearest<300).sum()),
      "definition":"경계 내 실제 대여·유효 좌표 대여소의 모든 비순서쌍. 자기 제외, 엄격한300m 미만."}
def metrics(rows,method="legacy_equal"):
    values=[r["methods"][method] for r in rows]
    valid=[r for r in values if r["candidate_generated"]]
    hits=sum(r["hit10"] for r in values)
    return {"n":len(rows),"generated":len(valid),"generation_rate":len(valid)/len(rows) if rows else None,
      "hits10":hits,"recovery_rate":hits/len(rows) if rows else None,
      "conditional_recovery_rate":hits/len(valid) if valid else None,"conditional_n":len(valid),
      "conditional_error_m":p.quantiles([r["nearest_top10_error_m"] for r in valid if r["nearest_top10_error_m"] is not None]),
      "denominator_note":"후보 비생성도 전체 복구율 분모에 포함. 조건부 복구율·위치오차는 후보가 있던 사례만."}
def evaluate(static,graph,target,city,seed):
    sid=target["station_id"];hidden=static["index"][sid];pool=static["pools"]["legacy"]
    rentals,returns,audit=p.remove_one(static,graph,sid)
    nearest=np.where(pool["nearest_indices"][:,0]==hidden,pool["nearest_distances"][:,1],pool["nearest_distances"][:,0])
    demand=np.asarray(pool["demand_matrix"].dot(rentals)).ravel()
    valid=(nearest>300)&((demand>0)|(pool["facilities"]>0))
    ix=np.flatnonzero(valid);ids=pool["sort_ids"][ix]
    features={"facility":pool["facilities"][ix],"demand":demand[ix],"gap":pool["gap"][ix]}
    if city!="sejong":features["population"]=pool["population"][ix]
    # Same feature addition order and tie order as frozen baseline.
    keys=([] if city=="sejong" else ["population"])+["facility","demand","gap"]
    percentiles={k:p.pct(features[k]) for k in keys}
    scores=sum((1/len(keys))*percentiles[k] for k in keys)
    orders={"legacy_equal":np.lexsort((ids,-scores)),"legacy_demand":np.lexsort((ids,-features["demand"]))}
    point=np.asarray(m.PROJECT(target["longitude"],target["latitude"]))
    distance=np.linalg.norm(pool["xy"][ix]-point,axis=1);good=distance<=300
    rows={}
    for method,order in orders.items():
        match=np.flatnonzero(good[order]);rank=int(match[0])+1 if len(match) else None
        rows[method]={"candidate_count":len(ix),"candidate_generated":bool(good.any()),"best_rank":rank,
          "hit10":bool(rank and rank<=10),"hit20":bool(rank and rank<=20),"hit30":bool(rank and rank<=30),
          "nearest_top10_error_m":float(distance[order[:10]].min()) if len(order) else None}
    order=orders["legacy_equal"];rank_for=np.empty(len(ix),dtype=int);rank_for[order]=np.arange(1,len(ix)+1)
    closest=int(np.lexsort((ids,distance))[0]) if len(ix) else None
    diagnostic=None
    if closest is not None and good.any():
        diagnostic={"station_id":sid,"station_name":target.get("station_name"),"pool_size":len(ix),
          "nearest_candidate_id":str(ids[closest]),"nearest_candidate_distance_m":float(distance[closest]),
          "nearest_candidate_rank":int(rank_for[closest]),"nearest_candidate_rank_percent":100*float(rank_for[closest])/len(ix),
          "best_matching_rank":rows["legacy_equal"]["best_rank"],
          "feature_percentiles":{k:float(percentiles[k][closest]) for k in keys},
          "feature_values":{k:float(features[k][closest]) for k in keys},
          "equal_score":float(scores[closest]),"top10":rows["legacy_equal"]["hit10"],
          "top20":rows["legacy_equal"]["hit20"],"top30":rows["legacy_equal"]["hit30"],
          "pool_ids_sha256":hashlib.sha256(json.dumps(ids.tolist()).encode()).hexdigest(),
          "top30_ids":ids[order[:30]].tolist()}
    rng=np.random.default_rng(seed)
    random_hits=[bool(good[rng.choice(len(ix),min(10,len(ix)),replace=False)].any()) if len(ix) else False for _ in range(30)]
    return {"station_id":sid,"methods":rows,"audit":audit,"diagnostic":diagnostic,"random_hits":random_hits}
def comparisons(rows):
    totals=np.sum([r["random_hits"] for r in rows],axis=0).astype(int).tolist()
    return [{"method":"기존 방법","hits":sum(r["methods"]["legacy_equal"]["hit10"] for r in rows),"n":len(rows)},
      {"method":"단순 수요 순위","hits":sum(r["methods"]["legacy_demand"]["hit10"] for r in rows),"n":len(rows)},
      {"method":"무작위 30회","hits":float(np.mean(totals)),"min":min(totals),"max":max(totals),
       "replicates":30,"totals":totals,"n":len(rows)}]
def rank_summary(rows):
    cases=[r["diagnostic"] for r in rows if r["diagnostic"] and not r["methods"]["legacy_equal"]["hit10"]]
    fractions=[r["nearest_candidate_rank_percent"] for r in cases]
    return {"n":len(cases),"nearest_rank_percent":p.quantiles(fractions),
      "within15":sum(x<=15 for x in fractions),"between15and50":sum(15<x<=50 for x in fractions),
      "over50":sum(x>50 for x in fractions),
      "hits10":sum(r["top10"] for r in cases),"hits20":sum(r["top20"] for r in cases),"hits30":sum(r["top30"] for r in cases),
      "feature_percentile_medians":{k:float(np.median([r["feature_percentiles"][k] for r in cases if k in r["feature_percentiles"]]))
          for k in ("population","facility","demand","gap") if any(k in r["feature_percentiles"] for r in cases)},
      "cases":cases,"note":"순위%는1위가1/M, 마지막이100%. 최근접 후보 순위와300m내 최상위 후보 순위는 별개."}
def reserve_holdout(protocol,city,start,end,source_sha256,receipt):
    from datetime import date
    if city not in protocol["latest_seen_end"] or date.fromisoformat(start)<=date.fromisoformat(protocol["latest_seen_end"][city]):
        raise ValueError("이미 본 기간은 hold-out으로 사용할 수 없음")
    if date.fromisoformat(end)<date.fromisoformat(start) or len(source_sha256)!=64 or any(c not in "0123456789abcdef" for c in source_sha256):
        raise ValueError("기간·새 원본 해시 확인 필요")
    # A single study-wide reservation; never silently retry another city or period.
    with Path(receipt).open("x") as stream:
        json.dump({"city":city,"start":start,"end":end,"source_sha256":source_sha256,
          "status":"reserved_once","protocol_sha256":hashlib.sha256(json.dumps(protocol,sort_keys=True).encode()).hexdigest()},stream)

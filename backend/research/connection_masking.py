"""Exploratory same-pool scoring. The hidden station's BOTH flow endpoints are excluded."""
import numpy as np
from backend.research import station_protocol as p,method_validation as m
def retained_connection(static,flows,sid):
 out=np.zeros(len(static["index"]));removed=0
 for f in flows:
  if sid in (f["home"],f["near"]):removed+=f["count"];continue
  i=static["index"].get(f["home"])
  if i is not None:out[i]+=f["count"]
 assert out[static["index"][sid]]==0
 return out,removed
def evaluate(static,graph,target,city,threshold,flows):
 sid=target["station_id"];hidden=static["index"][sid];rentals,returns,audit=p.remove_one(static,graph,sid)
 link,removed=retained_connection(static,flows,sid)
 pool=static["pools"]["legacy"]
 nearest=np.where(pool["nearest_indices"][:,0]==hidden,pool["nearest_distances"][:,1],pool["nearest_distances"][:,0])
 demand=np.asarray(pool["demand_matrix"].dot(rentals)).ravel()
 connection=np.asarray(pool["demand_matrix"].dot(link)).ravel()
 valid=(nearest>threshold)&((demand>0)|(pool["facilities"]>0));ix=np.flatnonzero(valid)
 features=([pool["population"][ix]] if city!="sejong" else [])+[pool["facilities"][ix],demand[ix],pool["gap"][ix]]
 scores={"equal":sum((1/len(features))*p.pct(v) for v in features),"demand":demand[ix],"connection":connection[ix]}
 point=np.asarray(m.PROJECT(target["longitude"],target["latitude"]));distance=np.linalg.norm(pool["xy"][ix]-point,axis=1)
 results={}
 for name,score in scores.items():
  order=np.lexsort((pool["sort_ids"][ix],-score));good=np.flatnonzero(distance[order]<=300);rank=int(good[0])+1 if len(good) else None
  selected=order[:10]
  # Sum-per-candidate can overlap; report union home stations instead.
  union=pool["demand_matrix"][ix[selected]].sum(axis=0).A1>0 if len(selected) else np.zeros(len(link),dtype=bool)
  results[name]={"candidate_count":len(ix),"generated":bool(good.size),"best_rank":rank,"hit10":bool(rank and rank<=10),
    "hit20":bool(rank and rank<=20),"random_expected10":p.random_hit(len(ix),int(np.sum(distance<=300)),10),
    "unique_linked_home_count_top10":int(np.sum(union&(link>0))),"retained_connection_count_union_top10":int(link[union].sum()),
    "zero_scored_candidate_fraction":float(np.mean(score==0)) if len(score) else None}
 return {"station_id":sid,"audit":audit,"removed_connection_trips":removed,"hidden_connection_feature":float(link[hidden]),"methods":results}

"""Descriptive time-window imbalance and neighboring-station use; no causal claims."""
from collections import Counter,defaultdict
import math
import numpy as np
from sklearn.neighbors import BallTree

EARTH_M=6371008.8
WINDOWS={"morning":(7,10),"evening":(17,20)}
MIN_DAYS=7
MIN_EVENTS=30
PERSISTENCE=.75

def summary(values):
    a=np.asarray(values,dtype=float)
    return {"n":len(a),"median":float(np.median(a)) if len(a) else None,
            "p25":float(np.quantile(a,.25)) if len(a) else None,
            "p75":float(np.quantile(a,.75)) if len(a) else None}

def imbalance(rows,stations,observed_dates):
    """Rows are unique station/date/window aggregates. Zero-event observed dates remain denominator."""
    dates=set(observed_dates);month_days=Counter(d[:7] for d in dates)
    states={};seen=set();excluded=Counter();previous_date=None
    for sid,date,window,rentals,returns in rows:
        r,q=int(rentals or 0),int(returns or 0)
        if r<0 or q<0:raise ValueError("Negative observed use")
        if window not in WINDOWS or date not in dates:raise ValueError("Unexpected date/window")
        if sid not in stations:
            excluded["rental_count"]+=r;excluded["return_count"]+=q;continue
        if previous_date is not None and date<previous_date:raise ValueError("Rows must be date ordered")
        if date!=previous_date:seen.clear();previous_date=date
        key=(sid,window);daykey=(sid,date,window)
        if daykey in seen:raise ValueError("Duplicate daily window")
        # Store duplicate guards only for a single date: builder orders by date.
        seen.add(daykey)
        a=states.setdefault(key,{"r":0,"q":0,"positive_days":0,"negative_days":0,"active_days":0,"months":defaultdict(lambda:[0,0])})
        a["r"]+=r;a["q"]+=q;a["positive_days"]+=int(r>q);a["negative_days"]+=int(q>r)
        a["active_days"]+=int(r+q>0);a["months"][date[:7]][0]+=r;a["months"][date[:7]][1]+=q
    output=[]
    for (sid,window),a in states.items():
        r,q=a["r"],a["q"];net=r-q;direction="대여 우세" if net>0 else "반납 우세" if net<0 else "균형"
        same=a["positive_days"] if net>0 else a["negative_days"] if net<0 else 0
        ratio=same/len(dates) if dates else None
        monthly=[{"month":mo,"rental_count":a["months"].get(mo,[0,0])[0],
                  "return_count":a["months"].get(mo,[0,0])[1],"observed_days":n} for mo,n in sorted(month_days.items())]
        same_months=sum((v["rental_count"]-v["return_count"])*net>0 for v in monthly) if net else 0
        enough=len(dates)>=MIN_DAYS and r+q>=MIN_EVENTS
        output.append({**stations[sid],"window":window,"rental_count":r,"return_count":q,"net_outflow":net,
             "direction":direction,"absolute_net":abs(net),"net_per_observed_day":net/len(dates) if dates else None,
             "imbalance_ratio":net/(r+q) if r+q else None,"observed_days":len(dates),
             "active_days":a["active_days"],"same_direction_days":same,"direction_persistence":ratio,
             "zero_or_balanced_days":len(dates)-a["positive_days"]-a["negative_days"],
             "same_direction_months":same_months,"observed_months":len(month_days),"monthly":monthly,
             "month_persistence":same_months/len(month_days) if len(month_days)>1 else None,
             "enough_observations":enough,"persistent":bool(enough and net and ratio>=PERSISTENCE),
             "repeated_months":bool(enough and len(month_days)>1 and same_months/len(month_days)>=PERSISTENCE)})
    groups=[]
    for window in WINDOWS:
        for positive in (True,False):
            selected=[r for r in output if r["window"]==window and (r["net_outflow"]>0 if positive else r["net_outflow"]<0) and r["persistent"]]
            selected.sort(key=lambda r:(-r["absolute_net"],r["station_id"]))
            groups.append({"window":window,"direction":"대여 우세" if positive else "반납 우세",
                           "candidate_count":len(selected),"top":selected[:10]})
    return {"groups":groups,"station_windows":sorted(output,key=lambda r:(r["station_id"],r["window"])),
            "excluded_location_events":dict(excluded),"observed_days":len(dates),"months":dict(sorted(month_days.items()))}

BANDS=((0,100),(100,300),(300,500),(500,1000))
def neighbors(stations,rentals,days):
    """Unordered pairs <=1km; distance association, never substitution/complementarity."""
    if days<=0:return {"available":False,"message":"관측일 없음"}
    active=[s for s in stations if rentals.get(s["station_id"],0)>0]
    active.sort(key=lambda r:r["station_id"])
    if len(active)<2:return {"available":False,"message":"유효 이용 대여소 2곳 미만"}
    coords=np.radians([[s["latitude"],s["longitude"]] for s in active])
    tree=BallTree(coords,metric="haversine")
    ds,ix=tree.query(coords,k=2)
    nearest=ds[:,1]*EARTH_M
    bins=[{"pair_count":0,"combined_daily":[],"balance":[],"examples":[]} for _ in BANDS]
    ids,dist=tree.query_radius(coords,r=1000/EARTH_M,return_distance=True,sort_results=True)
    for i,(js,dd) in enumerate(zip(ids,dist)):
        for j,d in zip(js,dd):
            j=int(j)
            if j<=i:continue
            meters=float(d*EARTH_M)
            bi=next((k for k,(lo,hi) in enumerate(BANDS) if lo<=meters<hi),None)
            if bi is None:continue
            a,b=active[i],active[j];x=rentals[a["station_id"]];y=rentals[b["station_id"]];combined=x+y
            v=bins[bi];v["pair_count"]+=1;v["combined_daily"].append(combined/days)
            v["balance"].append(min(x,y)/combined if combined else 0)
            row={"a":a["station_id"],"a_name":a["station_name"],"b":b["station_id"],"b_name":b["station_name"],
                 "distance_m":meters,"a_rentals":x,"b_rentals":y,"combined_per_day":combined/days}
            v["examples"].append(row);v["examples"].sort(key=lambda r:(-r["combined_per_day"],r["a"],r["b"]));del v["examples"][5:]
    bands=[]
    for (lo,hi),b in zip(BANDS,bins):
        bands.append({"min_m":lo,"max_m":hi,"pair_count":b["pair_count"],
                      "combined_daily_rentals":summary(b["combined_daily"]),"smaller_station_share":summary(b["balance"]),"examples":b["examples"]})
    nearest_groups=[]
    for lo,hi in (*BANDS,(1000,math.inf)):
        use=[rentals[s["station_id"]]/days for s,d in zip(active,nearest) if lo<=d<hi]
        nearest_groups.append({"min_m":lo,"max_m":hi if math.isfinite(hi) else None,"stations":len(use),"daily_rentals":summary(use)})
    return {"available":True,"active_stations":len(active),"observed_days":days,
            "nearest_other_m":summary(nearest),"pair_bands":bands,"nearest_station_groups":nearest_groups,
            "within1000_pair_count":sum(v["pair_count"] for v in bands),"pairs_independent":False}

"""Isolated synthetic fixtures, never user-facing observed data."""
import math
import numpy as np
import pytest
from shapely.geometry import box
from backend.research import station_protocol as p,method_validation as m

def station(sid,x,y,count=10):
    a,b=m.PROJECT(127,37.5);lon,lat=m.UNPROJECT(a+x,b+y)
    return {"station_id":sid,"station_name":sid,"latitude":lat,"longitude":lon,
            "coordinate_valid":True,"rental_count":count,"return_count":0,"nearest_anchor_distance_m":1000}

def edge(a,b,n):return {"origin_station_id":a,"destination_station_id":b,"trip_count":n}

def test_incremental_removal_includes_incoming_outgoing_self_and_unknown_endpoints():
    static={"index":{"a":0,"b":1,"c":2}}
    od=[edge("a","b",3),edge("c","a",4),edge("a","a",5),edge("b","c",7),edge("a","unknown",9)]
    graph=p.od_index(static,od)
    rentals,returns,audit=p.remove_one(static,graph,"a")
    assert rentals.tolist()==[0,7,0]
    assert returns.tolist()==[0,0,7]
    assert audit["removed_trips"]==21 and audit["retained_trips"]==7
    assert graph["rentals"][0]==17

def test_random_probability_is_same_pool_without_replacement():
    assert p.random_hit(10,1,10)==1
    assert p.random_hit(100,1,10)==pytest.approx(.1)
    from math import comb
    assert p.random_hit(20,3,5)==pytest.approx(1-comb(17,5)/comb(20,5))
    assert p.random_hit(0,0,10)==0 and p.random_hit(100,0,10)==0

def test_sampling_is_fixed_stratified_and_prior_masks_are_excluded():
    a,b=m.PROJECT(127,37.5)
    rows=[station(str(i),(i%12)*100,(i//12)*100,i+1) for i in range(144)]
    boundary=box(a-100,b-100,a+1500,b+1500)
    first,meta=p.sample(rows,boundary,{"0","1","2"},seed=10)
    second,_=p.sample(rows,boundary,{"0","1","2"},seed=10)
    assert len(first)==100 and len({s["station_id"] for s in first})==100
    assert [s["station_id"] for s in first]==[s["station_id"] for s in second]
    assert not {s["station_id"] for s in first}&{"0","1","2"}

def test_static_candidates_do_not_use_target_values_and_legacy_matches_reference():
    rows=[station("a",-800,0),station("b",800,0),station("hidden",0,800)]
    a,b=m.PROJECT(127,37.5);boundary=box(a-1600,b-1600,a+1600,b+1600)
    districts=[{"geometry":boundary,"name":"fixture","population_density_km2":100}]
    anchors=[{"lat":37.5,"lon":127.}]
    facilities=[{"lat":37.5,"lon":127.}]
    od=[edge("a","b",40),edge("b","a",30),edge("hidden","a",999)]
    training,_=m.retain_training(rows,od,[])
    static=p.prepare(boundary,training,facilities,districts,anchors,"seoul")
    graph=p.od_index(static,od)
    target=next(s for s in training if s["station_id"]=="hidden")
    result=p.evaluate(static,graph,target,"seoul")
    removed,_=m.retain_training(rows,od,["hidden"])
    reference,_=m.grid_candidates(boundary,m.baseline_geometry(anchors,boundary,500),removed,facilities,districts)
    for k in (10,20):
        assert result["methods"]["legacy_equal"]["hit"+str(k)]==bool(m.geographic_matches([target],reference[:k])["hits"])
    changed={**target,"rental_count":9999999}
    other=p.evaluate(static,graph,changed,"seoul")
    assert result["methods"]==other["methods"]
    assert result["conditional_features"]==other["conditional_features"]
    assert "sort_ids" in static["pools"]["legacy"]

def test_failed_generation_stays_in_all_denominators(monkeypatch):
    monkeypatch.setattr(p,"BOOTSTRAPS",20)
    methods={name:{"hit10":False,"hit20":False,"top5percent":False,"candidate_generated":False,
                  "random_hit10":0.,"random_hit20":0.,"rank_fraction":None,"nearest_top10_error_m":None}
             for name in p.METHODS}
    rows=[{"block":[0,0],"methods":methods,"observed_rentals":1,
           "conditional_features":{k:None for k in ("combined_percentile","nearby_rental1000","kde300","facilities500")}}]
    r=p.aggregate(rows,42)
    assert r["methods"]["legacy_equal"]["n"]==1
    assert r["methods"]["legacy_equal"]["generated"]==0
    assert r["correlations"]["combined_percentile"]["spearman"] is None

def test_distance_summary_self_is_not_the_nearest_other_station():
    rows=[station("a",0,0),station("b",100,0),station("c",1000,0)]
    a,b=m.PROJECT(127,37.5);boundary=box(a-1500,b-1500,a+1500,b+1500)
    static=p.prepare(boundary,rows,[{"lat":37.5,"lon":127.}],
                     [{"geometry":boundary,"name":"fixture","population_density_km2":100}],
                     [{"lat":37.5,"lon":127.}],"seoul")
    assert all(static["other_distance"]>0)
    audit=p.distance_audit(static,{"a","b"})
    assert audit["active_in_boundary"]["nearest_other_station_m"]["n"]==2
    assert audit["located_master"]["nearest_other_station_m"]["n"]==3

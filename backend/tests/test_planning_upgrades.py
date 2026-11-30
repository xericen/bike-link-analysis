"""Synthetic fixtures for the two new exploratory variants and independent review order."""
import numpy as np
from shapely.geometry import box
from backend.research import planning_upgrades as u,station_protocol as p,method_validation as m
from backend.tests.test_station_protocol import station,edge
def fixture():
 rows=[station("a",-800,0),station("b",800,0),station("hidden",0,800)]
 a,b=m.PROJECT(127,37.5);boundary=box(a-1600,b-1600,a+1600,b+1600)
 districts=[{"geometry":boundary,"name":"fixture","population_density_km2":100}]
 anchors=[{"lat":37.5,"lon":127.}];facilities=[{"lat":37.5,"lon":127.}]
 od=[edge("a","b",40),edge("b","a",30),edge("hidden","a",999)]
 rows,_=m.retain_training(rows,od,[])
 static=p.prepare(boundary,rows,facilities,districts,anchors,"seoul")
 u.augment(static,boundary,districts,anchors,"seoul")
 return static,p.od_index(static,od),rows[-1]
def test_legacy_exact_parity_and_equal_spacing():
 static,graph,target=fixture();row=u.evaluate(static,graph,target,"seoul",300)
 old=p.evaluate(static,graph,target,"seoul")["methods"]["legacy_equal"]
 assert row["methods"]["legacy300"]["best_rank"]==old["best_rank"]
 assert row["methods"]["observed_p25"]==row["methods"]["legacy300"]
def test_lower_spacing_adds_pool_not_guaranteed_success():
 static,graph,target=fixture();before=graph["rentals"].copy()
 r=u.evaluate(static,graph,target,"seoul",50)
 assert r["methods"]["observed_p25"]["candidate_count"]>=r["methods"]["legacy300"]["candidate_count"]
 assert np.array_equal(before,graph["rentals"])
 assert r["audit"]["hidden_rental_feature"]==0
def test_anchor_lattice_is_restricted_and_not_target_insertion():
 static,_,_=fixture();ix=static["anchor_variant"]["ix"]
 assert len(ix)<len(static["pools"]["dense"]["xy"]) and len(ix)>0
 pts=static["pools"]["dense"]["points"][ix]
 from sklearn.neighbors import BallTree
 d=BallTree(np.radians([[37.5,127.]]),metric="haversine").query(np.radians(pts))[0]*m.EARTH_M
 assert d.max()<=300
def test_review_order_keeps_unconfirmed_out_of_rank_and_handles_missing_gain5():
 rows=[{"site_id":"unknown","original_rank":1,"model_gain_minutes":None,"top10_fraction":1},
 {"site_id":"slow","original_rank":2,"model_gain_minutes":-1,"gain_5min":-4,"top10_fraction":1},
 {"site_id":"fast","original_rank":3,"model_gain_minutes":5,"gain_5min":2,"top10_fraction":.5}]
 ordered=u.review_order(rows)
 assert ordered[0]["site_id"]=="fast" and ordered[0]["review_rank"]==1
 assert ordered[-1]["review_rank"] is None and rows[0]["original_rank"]==1
 assert u.review_order([{"original_rank":1,"model_gain_minutes":1,"gain_5min":None}])[0]["review_rank"]==1

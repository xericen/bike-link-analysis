"""Synthetic fixtures only: daily denominators, exact band edges and no causal claims."""
from backend.research import usage_discovery as d
import pytest
def station(sid,lat=37,lon=127):
    return {"station_id":sid,"station_name":sid,"latitude":lat,"longitude":lon}
def test_zero_days_stay_in_persistence_denominator():
    dates=["2025-12-"+str(i).zfill(2) for i in range(1,9)]
    rows=[("A",date,"morning",10,0) for date in dates[:4]]
    result=d.imbalance(rows,{"A":station("A")},dates)["station_windows"][0]
    assert result["direction_persistence"]==.5 and not result["persistent"]
    assert result["zero_or_balanced_days"]==4 and result["month_persistence"] is None
def test_exact_threshold_reversal_and_months():
    dates=[f"2025-{mo:02d}-{day:02d}" for mo in (11,12) for day in (1,2,3,4)]
    rows=[("A",date,"morning",10 if i<6 else 0,0 if i<6 else 2) for i,date in enumerate(dates)]
    r=d.imbalance(rows,{"A":station("A")},dates)["station_windows"][0]
    assert r["persistent"] and r["direction_persistence"]==.75
    assert r["net_outflow"]==56 and r["repeated_months"]
def test_negative_duplicate_and_date_rejected():
    with pytest.raises(ValueError):d.imbalance([("A","2025-12-01","morning",-1,0)],{"A":station("A")},["2025-12-01"])
    rows=[("A","2025-12-01","morning",1,0)]*2
    with pytest.raises(ValueError):d.imbalance(rows,{"A":station("A")},["2025-12-01"])
def test_missing_coordinate_exclusion_is_audited():
    r=d.imbalance([("X","2025-12-01","morning",2,3)],{},["2025-12-01"])
    assert not r["station_windows"] and r["excluded_location_events"]=={"rental_count":2,"return_count":3}
def test_unordered_pairs_no_self_and_daily_scale():
    s=[station("A"),station("B",37,127.001),station("C",37,127.003)]
    r=d.neighbors(s,{"A":10,"B":20,"C":30},10)
    assert r["within1000_pair_count"]==3
    assert sum(b["pair_count"] for b in r["pair_bands"])==3
    assert sum(b["stations"] for b in r["nearest_station_groups"])==3
    assert r["pair_bands"][0]["combined_daily_rentals"]["median"]==3
    assert r["nearest_other_m"]["median"]>0 and not r["pairs_independent"]
def test_no_use_or_one_location_is_unavailable():
    assert not d.neighbors([station("A")],{"A":1},1)["available"]
    assert not d.neighbors([],{},0)["available"]

from backend.tests.local_requirements import requires_local_files, requires_local_inputs
import hashlib,json
from pathlib import Path
import pytest
from backend.research.station_protocol_view import read
from backend.research import station_bottleneck as b,method_validation as m
OUT=m.ROOT/"docs/station-bottleneck-20261125-v1"
@pytest.mark.parametrize("city,scope,count",[("all","common",3),("seoul","individual",1),("daejeon","individual",1),("sejong","common",1)])
@requires_local_inputs("docs/station-protocol-20261124-v1/inputs.json")
def test_scope_metrics_and_common_diagnostics_are_distinct(city,scope,count):
    d=read(city,scope)
    assert d["available"] and d["bottleneck"]["available"] and len(d["bottleneck"]["cities"])==count
    for c in d["cities"]:
        a=c["diagnostics"]
        assert a["conditional_n"]==c["evaluation"]["methods"]["legacy_equal"]["generated"]
        assert a["conditional_error_m"]["n"]==a["conditional_n"]
        if c["city"]=="sejong" and scope=="common":assert a["conditional_n"]==6
    assert all(c["period_start"]=="2025-12-01" for c in d["bottleneck"]["cities"])
def test_frozen_variation_has_no_december_performance_or_holdout_claim():
    protocol=json.loads((OUT/"protocol.json").read_text())
    for name,digest in protocol["inputs"].items():
        assert hashlib.sha256((m.ROOT/name).read_bytes()).hexdigest()==digest
    assert protocol["variant"]["december_performance_evaluated"] is False
    assert protocol["holdout"]["study_evaluation_budget"]==1
    assert protocol["holdout"]["status"]=="awaiting_new_unseen_period"
    assert not (OUT/"holdout-reservation.json").exists()
def test_twenty_six_failed_cases_and_budget_diagnosis_reproduce():
    d=json.loads((OUT/"summary.json").read_text())
    assert d["cities"]["seoul"]["rank_diagnosis"]["n"]==17
    assert d["cities"]["daejeon"]["rank_diagnosis"]["n"]==9
    for city in m.CITIES:
        a=d["cities"][city]["rank_diagnosis"]
        assert a["n"]==a["within15"]+a["between15and50"]+a["over50"]
        assert a["hits10"]<=a["hits20"]<=a["hits30"]
def test_uniform_sample_does_not_change_when_popularity_order_changes():
    point=m.Point(*m.PROJECT(127,37.5))
    boundary=point.buffer(3000)
    rows=[{"station_id":str(i),"coordinate_valid":True,"rental_count":i+1,"longitude":127+(i%10)*.0001,"latitude":37.5+(i//10)*.0001} for i in range(200)]
    first=b.uniform_sample(rows,boundary,70)
    second=b.uniform_sample([{**r,"rental_count":201-r["rental_count"]} for r in rows],boundary,70)
    assert len(first)==100 and {s["station_id"] for s in first}=={s["station_id"] for s in second}

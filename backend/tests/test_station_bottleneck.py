import json
import numpy as np
import pytest
from backend.research import station_bottleneck as b

def test_pair_denominators_are_not_nearest_neighbor_share():
    rows=[{"latitude":37,"longitude":127},{"latitude":37,"longitude":127.001},{"latitude":37,"longitude":127.05}]
    a=b.distance_audit(rows)
    assert a["unordered_pairs"]==3 and a["pairs_under_300m"]==1
    assert a["nearest_under_300m"]==2 and a["nearest"]["n"]==3

def test_generation_and_conditional_denominators():
    rows=[{"methods":{"legacy_equal":{"candidate_generated":g,"hit10":h,"nearest_top10_error_m":e}}} for g,h,e in [(False,False,1000),(True,False,700),(True,True,100)]]
    a=b.metrics(rows)
    assert a["generation_rate"]==pytest.approx(2/3)
    assert a["conditional_recovery_rate"]==.5 and a["recovery_rate"]==pytest.approx(1/3)
    assert a["conditional_error_m"]["n"]==2 and a["conditional_error_m"]["median"]==400
    assert b.metrics(rows[:1])["conditional_recovery_rate"] is None

def test_random_comparison_uses_all_runs_not_the_best():
    rows=[{"random_hits":[False]*29+[True],"methods":{"legacy_equal":{"hit10":False},"legacy_demand":{"hit10":True}}}]
    a=b.comparisons(rows)
    assert len(a)==3 and a[2]["hits"]==pytest.approx(1/30) and a[2]["max"]==1

def test_holdout_refuses_seen_dates_and_second_run(tmp_path):
    protocol={"latest_seen_end":{"seoul":"2025-12-31"}}
    path=tmp_path/"receipt.json"
    with pytest.raises(ValueError):b.reserve_holdout(protocol,"seoul","2025-12-01","2025-12-31","0"*64,path)
    b.reserve_holdout(protocol,"seoul","2026-01-01","2026-01-31","0"*64,path)
    with pytest.raises(FileExistsError):b.reserve_holdout(protocol,"seoul","2026-02-01","2026-02-28","0"*64,path)
    assert json.loads(path.read_text())["start"]=="2026-01-01"

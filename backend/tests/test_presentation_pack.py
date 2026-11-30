"""Presentation evidence and failures found in three real free-form questions."""
import json,math
from pathlib import Path
from backend.agents import solar
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/"docs/presentation-ready-20261126"
def test_representatives_are_original_rank1_and_keep_failed_routes():
    rows=json.loads((OUT/"candidates.json").read_text())
    for r in rows:
        source=json.loads((OUT/(r["city"]+"-source.json")).read_text())
        original=next(s for s in source["cities"][0]["candidates"] if s["rank"]==1)
        assert r["site_id"]==original["site_id"] and r["nearby_rentals_1000m"]==original["nearby_rentals_1000m"]
        assert math.isclose(r["added_area_km2"]*1e6,original["potential_added_area_m2"])
        if r["route_status"]!="model_connected":assert r["model_gain_minutes"] is None
    assert len(rows)==3 and sum(r["route_status"]!="model_connected" for r in rows)==2
def test_individual_centrality_has_metric_without_computing_scores(monkeypatch):
    from backend.presentation import individual
    expected={"available":True,"rankings":[{"station_id":"A","station_name":"fixture station","pagerank":.2}]}
    monkeypatch.setattr(individual,"tool",lambda *a:dict(expected))
    result=solar.run_tool("get_centrality_ranking",{"region_id":"seoul","metric":"page_rank","top_n":1})
    assert result["metric"]=="pagerank" and result["rankings"]==expected["rankings"]
    report=solar._report("PageRank 한 곳","",[{"tool":"get_centrality_ranking","arguments":{"region_id":"seoul"},"result":result}])
    assert report["key_findings"][0]["value"]==.2
    assert "error" in solar.run_tool("get_centrality_ranking",{"region_id":"seoul","metric":"nonsense"})
def test_actual_sejong_unverified_name_and_maximum_are_withheld():
    raw=json.loads((OUT/"sejong-live-response.json").read_text())["data"]
    result=solar.finalize_answer("세종의 신규 대여소 후보 1위",raw["answer"],raw["evidence"],raw["analysis_context"])
    assert not result["completion_validation"]["passed"] and result["answer_basis"]=="tool_summary"
    assert "시 전체에서 가장 많" not in result["answer"]
    assert "(보람동_금강시티타워 앞)" not in result["answer"]
def test_candidate_district_label_is_not_a_false_positive():
    from backend.agents.completion_checks import check
    evidence=[{"tool":"get_project_conclusion","result":{"cities":[{"candidates":[{"site_id":"grid-1-2","district":"세종시","nearby_rentals_1000m":10}]}]}}]
    assert check("grid-1-2(세종시)는 검토 후보입니다.",evidence)["passed"]

def test_actual_daejeon_aggregate_is_not_all_days_persistence():
    raw=json.loads((OUT/"daejeon-live-response.json").read_text())["data"]
    result=solar.finalize_answer("대전 반복 불균형",raw["answer"],raw["evidence"],raw["analysis_context"])
    assert not result["completion_validation"]["passed"] and result["answer_basis"]=="tool_summary"
def test_weekday_weekend_total_direction_is_allowed():
    from backend.agents.completion_checks import check
    evidence=[{"tool":"get_station_imbalance","result":{"stations":[{"persistence_ratio":.69}]}}]
    assert check("평일584일·주말233일의 합계는 모두 순유출입니다.",evidence)["passed"]

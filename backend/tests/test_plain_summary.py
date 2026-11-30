"""Plain summaries must preserve real tool values, ties, missing evidence and withholding."""
import json
from pathlib import Path
from backend.agents.plain_summary import summarize
from backend.agents.solar import finalize_answer
ROOT=Path(__file__).resolve().parents[2]
def test_actual_three_city_response_is_readable_without_changing_report_facts():
    old=json.loads((ROOT/"docs/common-december-solar-20261118.json").read_text())["data"]
    out=finalize_answer("세 도시 이용 현황","근거에 없는123456789건",old["evidence"],
      context={"region_ids":["seoul","daejeon","sejong"],"date_start":"2025-12-01","date_end":"2025-12-31"})
    assert out["answer_basis"]=="tool_summary" and out["solar_answer"]=="근거에 없는123456789건"
    assert "1,954,344건" in out["answer"] and "368,491건" in out["answer"] and "164,366건" in out["answer"]
    assert "2025년 12월 19일" in out["answer"] and "17,089건" in out["answer"]
    assert "사람 수가 아니라" in out["answer"] and "31일" in out["answer"]
    values={(x["label"],x["value"]) for x in out["report"]["key_findings"]}
    for x in old["report"]["key_findings"]:
        assert (x["label"],x["value"]) in values
def test_ties_sparse_dates_and_other_tool_facts_are_preserved():
    evidence=[{"tool":"get_region_overview","result":{"region_id":"seoul","region_name":"서울","total_rentals":20,
      "observed_dates":["2025-12-01","2025-12-03","2025-12-03"],
      "daily":[{"date":"2025-12-01","rental_count":10},{"date":"2025-12-03","rental_count":10}]}}]
    text=summarize({"key_findings":[{"label":"ST-1 PageRank","region_id":"seoul","value":.4,"unit":""}]},evidence)
    assert "2일" in text and "31일" not in text
    assert "2025년 12월 1일, 2025년 12월 3일" in text and "ST-1 PageRank" in text
def test_empty_evidence_does_not_invent_data_and_zero_is_not_missing():
    text=summarize({"key_findings":[]},[])
    assert "확인된 수치를 찾지 못했습니다" in text and "0건" not in text
    text=summarize({"key_findings":[]},[{"tool":"get_region_overview","result":{"region_id":"seoul","region_name":"서울","total_rentals":0}}])
    assert "총 자전거 이용은 0건" in text and "가장 많은" not in text
def test_negative_model_gain_is_explained_with_correct_direction():
    text=summarize({"key_findings":[{"label":"grid-1-2 기본 경로 도보 대비 모델 단축(음수=느림)","value":-3.895,"unit":"분"}]},[])
    assert "grid-1-2" in text and "3.895분 느림" in text

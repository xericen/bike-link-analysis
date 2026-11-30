"""No external model calls: unsupported inputs, accounting, custom phrasing and deadlines."""
import pytest
from backend.agents import solar
from backend.agents.question_scope import assess
@pytest.mark.parametrize("text,status",[
 ("파스타 만드는 법 알려줘","out_of_scope"),
 ("서울 / 분석 기간: 2025-01-01 ~ 2025-12-31\n파스타 만드는 법 알려줘","out_of_scope"),
 ("자전거 이거 알려줘","needs_clarification"),
 ("현재 남은 자전거가 몇 대야?","data_unavailable"),
 ("내일 자전거 이용량 예측해줘","data_unavailable"),
 ("서울 실제 환승률 알려줘","data_unavailable"),
 ("지하철역과 먼 대여소 알려줘","supported"),
 ("아침마다 반납이 몰리는 곳은 어디야?","supported"),
 ("비슷한 시간대에 빌리는 대여소 찾아줘","supported"),
 ("코사인 유사도와 K-means 설명해줘","supported"),
 ("재고 없이 불균형을 판단할 때 한계가 뭐야?","supported"),
])
def test_question_scope(text,status):
 assert assess(text)[0]==status
def test_selected_context_can_resolve_short_reference():
 assert assess("선택한 곳 설명해줘",{"selected_station":{"station_id":"A"}})[0]=="supported"
def test_unsupported_never_calls_model_or_tool(monkeypatch):
 monkeypatch.delenv("UPSTAGE_API_KEY",raising=False)
 monkeypatch.setattr(solar,"OpenAI",lambda **k:(_ for _ in ()).throw(AssertionError("model call")))
 monkeypatch.setattr(solar,"run_tool",lambda *a:(_ for _ in ()).throw(AssertionError("tool call")))
 r=solar.chat("파스타 만드는 법 알려줘")
 assert r["answer_basis"]=="scope_guidance" and r["usage"]["total_tokens"]==0
 assert r["evidence"]==[] and r["suggested_questions"] and r["model"] is None
def test_supported_without_key_still_has_explicit_configuration_error(monkeypatch):
 monkeypatch.delenv("UPSTAGE_API_KEY",raising=False)
 with pytest.raises(solar.HTTPException) as exc:solar.chat("불균형 대여소 알려줘")
 assert exc.value.status_code==503

def test_empty_tool_results_skip_second_model_request(monkeypatch,tmp_path):
 from backend.tests.test_solar_recovery import setup_client,completion
 captured=setup_client(monkeypatch,tmp_path,[completion(True)])
 monkeypatch.setattr(solar,"run_tool",lambda *a:{"available":False,"message":"missing"})
 r=solar.chat("현황 조회")
 assert len(captured)==1 and r["question_status"]=="data_unavailable" and r["usage"]["total_tokens"]==12
 assert r["llm_status"]=="tool_data_unavailable"
def test_ambiguous_lookup_is_not_forced_into_tool_call():
 assert assess("조회")[0]=="out_of_scope"
def test_freeform_data_availability_question():
 assert assess("세종 데이터로 가능한 분석은?")[0]=="supported"

def test_no_suitable_tool_does_not_publish_ungrounded_model_answer(monkeypatch,tmp_path):
 from backend.tests.test_solar_recovery import setup_client,completion
 captured=setup_client(monkeypatch,tmp_path,[completion(False)])
 r=solar.chat("현황 조회")
 assert len(captured)==1 and captured[0]["tool_choice"]=="auto"
 assert r["llm_status"]=="no_matching_tool" and not r["evidence"]
 assert "15건" not in r["answer"] and r["usage"]["total_tokens"]==12

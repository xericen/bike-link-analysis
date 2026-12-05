"""Fast local scope checks, no model or analysis calls and no invented facts."""
import re

SUGGESTIONS=["현재 도시의 대여·반납 불균형을 알려줘.","이용량은 적지만 연결상 중요한 대여소를 알려줘.","개선 후보의 선정 이유와 한계를 설명해줘."]
TOPICS=re.compile(r"현황|가능한\s*분석|데이터로.*분석|대여|반납|이용량|이용률|이용건수|이용 건수|사용량|빌리|빌린|빌려|순유출|순유입|불균형|쏠림|군집|클러스터|k.?means|silhouette|실루엣|ari\b|cosine|유사|pagerank|페이지.?랭크|중심성|네트워크|연결|반복구간|이동|연계|환승|앵커|brt|지하철|정류장|거점|취약|후보|입지|설치|확충|재배치|커버|보완율|공백|시나리오|최적|mclp|탐욕|재발견|민감도|검증|월별|월간|시간대|패턴|역할|보고서|결론|get_[a-z_]+|bike.*(?:usage|station|trip)|rental|ridership",re.I)

def assess(question,context=None):
    q=question.strip()
    # React prefixes the city/date display; it is context, not evidence of a supported intent.
    q=re.sub(r"^[^\n]*분석 기간:[^\n]*\n","",q)
    compact=re.sub(r"\s+","",q)
    diagnostic=any(w in compact for w in ("미확보","없어서","없이","한계","확인가능","가능한지","자료가있"))
    if not diagnostic:
        if re.search(r"재고|남은자전거|남아있는자전거|거치가능|빈거치|고장난자전거",compact):
            return ("data_unavailable","실시간 자전거 재고·빈 거치대·고장 정보는 확보하지 않아 확인할 수 없습니다. 관측된 대여·반납 차이와 반복성은 분석할 수 있습니다.")
        if re.search(r"날씨|강수|기온|미세먼지",compact):
            return ("data_unavailable","현재 분석에는 기상 자료가 연결되어 있지 않아 날씨나 날씨의 영향을 계산할 수 없습니다.")
        if re.search(r"(내일|다음주|미래).*(수요|이용|몇대|예측)",compact):
            return ("data_unavailable","현재 서비스는 관측 이력과 공간 시나리오를 분석하며 미래 이용량을 예측하는 검증된 모델은 제공하지 않습니다.")
        if any(x in compact for x in ("실제환승률","실제환승자수","실제환승인원","실제환승건수")) or re.search(r"몇대.*(옮|재배치)|재배치.*몇대",compact):
            return ("data_unavailable","실제 환승률이나 필요한 재배치 대수는 현재 자료로 확정할 수 없습니다. 앵커 인접 이동 비중·공간 시나리오·대여반납 불균형과 구분해야 합니다.")
    if TOPICS.search(q):
        return ("supported",None)
    selected=context and (context.get("selected_station") or context.get("selected_candidates"))
    if selected and any(w in q for w in ("설명","어때","왜","이유","분석","살펴")):
        return ("supported",None)
    if re.search(r"자전거|서울|대전|세종|여기|이곳|이거|분석|추천",q):
        return ("needs_clarification","어떤 분석이 필요한지 조금 더 구체적으로 입력해 주세요. 예: 대여·반납 불균형, 중요한 연결 대여소, 개선 후보의 선정 이유.")
    return ("out_of_scope","이 서비스는 서울·대전·세종 공공자전거와 대중교통 연계 분석을 제공합니다. 현재 자료로 확인할 수 있는 질문을 입력해 주세요.")

def guidance(status,answer,report,context=None,evidence=None):
    return {"answer":answer,"answer_basis":"scope_guidance","question_status":status,"suggested_questions":SUGGESTIONS,
            "evidence":evidence or [],"report":report,"analysis_context":context,"model":None,"llm_status":"not_called",
            "usage":{"prompt_tokens":0,"completion_tokens":0,"total_tokens":0},"calls":[]}

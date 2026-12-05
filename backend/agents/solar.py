"""Solar tool calling over verified, local analysis results."""
import json
import os
import re
import time

from backend.agents.solar_checks import numeric_grounding, extrema_grounding, daily_extrema
from backend.agents.solar_audit import CallAudit
from datetime import date

from fastapi import HTTPException
from openai import AuthenticationError, OpenAI, RateLimitError, APITimeoutError, APIConnectionError, APIStatusError

from backend.presentation import anchors as anchor_presentation
from backend.presentation.anchors import anchor_name, distance_label, contextualize, scope_answer
from backend.services import real_data

REGION_ALIASES = {"서울": "seoul", "따릉이": "seoul", "대전": "daejeon", "타슈": "daejeon",
                  "세종": "sejong", "어울링": "sejong"}
REGIONS = {r["region_id"] for r in real_data.REGIONS}
METRICS = {"pagerank", "weighted_in_degree", "weighted_out_degree", "betweenness"}
TOOL_DEFINITIONS = {
    "get_connection_review": ("공통2025-12의 공백동네↔역 실제 OD·양방향반복일·조건부무작위기준·후보3곳연결수요. 경로부분은 별도공통10개월로 반드시 구분. 다른기간은미준비, 개인환승/실측/설치효과로해석금지", {"region_id":"string","date_range":"object"}, ["region_id"]),
    "get_project_conclusion": ("개별 도시의 전체기간 분석 결론 질문에 우선 사용하는 도구. 이 경우 scope=individual 필수. 최종3후보·월별 반복성·현 도로망 연결 사슬 결론. 공통10개월은 scope=common 명시 시 별도 참고 결과로만 설명하고 선택12월과 합산 금지. 실제 환승/설치효과/재고 검증 아님", {"region_id":"string","date_range":"object","scope":"string"}, ["region_id"]),
    "get_advanced_research": ("동일 K 입지 최적화·점수/탐욕 비교·주블록95%구간·시간홀드아웃 수요설명. 축소 후보 내 최적성과 관측 수요 대리변수를 구분. 운영 순위 변경·실제 설치효과·재배치 대수 추정 금지", {"region_id":"string","date_range":"object"}, ["region_id"]),
    "get_method_validation": ("선택 범위의 저장된 방법 점검. 전체 도시 비교는공통12월,개별도시는보유전체기간·전역. 정확한선택기간전달필수. 추가공통월연구는반환된경우만별도기간명시. 전체기간탐색을독립예측성공으로해석금지", {"region_id":"string","anchor_name":"string","station_id":"string","date_range":"object","top_n":"integer"}, ["region_id"]),
    "get_city_monthly_trends": ("선택 도시의 장기 월별 이용·역 주변 이용·후보 반복성. 연도 미지정 또는0은 보유 전체 기간. 특정 연도를 요청한 경우만 year 지정. 실제 display_start/display_end·selected_year를 명시하고 공통12월과 합산 금지", {"region_id":"string","year":"integer"}, ["region_id"]),
    "get_transit_demand_comparison": ("선택 기간과 일치하는 역별 지하철 승하차량과 역 300m·500m 내 공유자전거 대여·반납 활동 비교. 실제 환승률이 아닌 동시 집중 분석", {"region_id":"string","top_n":"integer","date_range":"object"}, ["region_id"]),
    "get_decision_evidence": ("고정 관측 기간의 후보3곳·중복 제거 면적·도로망 검증·PageRank/Cosine 판단 사례·환승 확인 한계. 선택 기간 일치 시만 제공", {"region_id":"string","date_range":"object"}, ["region_id"]),
    "get_site_planning": ("기존 대여소가 없는 격자의 신규 입지 후보. 인구밀도·시설·주변 수요 근거와 자료 시점 포함", {"region_id":"string","date_range":"object"}, ["region_id"]),
    "get_relocation_candidates": ("시간대 대여·반납 순유출입 기반 재배치 검토. 재고 미확보 시 이동 수량은 제안 불가", {"region_id":"string","date_range":"object"}, ["region_id"]),
    "get_transit_linkage": ("선택 도시·기간의 앵커300m 연계 OD(서울·대전=지하철역, 세종=BRT 정류장) 시간대별 건수와 비중. 실제 환승률 아님. 사전 집계만 조회", {"region_id":"string","date_range":"object"}, ["region_id"]),
    "get_transit_vulnerability": ("도시별 앵커(서울·대전 지하철, 세종 BRT) 500m 밖이며 실제 대여량이 있는 대여소 후보와 공간 시나리오. 실제 운영효과 아님", {"region_id":"string","date_range":"object"}, ["region_id"]),
    "get_improvement_ranking": ("최근접 앵커(서울·대전 지하철역, 세종 BRT 정류장) 거리에 따른 기존 대여소의 접근 결손·대여 수요·잠재 커버리지 검토 순위. 신규 입지는 get_site_planning 사용", {"region_id":"string","top_n":"integer","date_range":"object"}, ["region_id"]),
    "get_region_overview": ("지역의 관측 기간, 이용량, 시간대별 이용과 출처", {"region_id": "string", "date_range": "object"}, ["region_id"]),
    "get_station_details": ("대여소 실제 이용량, 좌표, 군집 세부 정보", {"region_id": "string", "station_id": "string", "date_range": "object"}, ["region_id", "station_id"]),
    "get_station_clusters": ("실제 이용 기록의 K-means 군집과 유형", {"region_id": "string", "date_range": "object"}, ["region_id"]),
    "get_centrality_ranking": ("전체 OD 그래프에서 계산한 중심성 순위", {"region_id": "string", "metric": "string", "top_n": "integer", "date_range": "object"}, ["region_id", "metric"]),
    "get_network_analysis": ("실제 OD 이동 연결, 상위 PageRank 노드 시각화", {"region_id": "string", "filters": "object", "date_range": "object"}, ["region_id"]),
    "find_similar_stations": ("시간대 패턴 코사인 유사 대여소", {"region_id": "string", "station_id": "string", "top_n": "integer", "date_range": "object"}, ["region_id", "station_id"]),
    "compare_region_patterns": ("지역별 기간과 비교 가능 범위", {"region_ids": "array", "date_range": "object"}, ["region_ids"]),
    "get_data_availability": ("원천 자료의 확보 상태 및 분석 가능 범위", {"region_id": "string"}, ["region_id"]),
    "get_cluster_stability": ("7일·14일·30일 K-means 군집 안정성과 ARI", {"region_id": "string", "date_range": "object"}, ["region_id"]),
    "get_station_imbalance": ("대여·반납 순유출, 불균형 비율과 지속성", {"region_id": "string", "top_n": "integer", "date_range": "object"}, ["region_id"]),
    "get_hidden_hubs": ("이용량 순위보다 연결 중심성 순위가 높은 대여소와 근거 연결", {"region_id": "string", "top_n": "integer", "date_range": "object"}, ["region_id"]),
    "get_hidden_hub_validation": ("특정 대여소의 이름·위치·대여/반납·TOP 10 연결·순위 백분위와 7·14·30일 민감도", {"region_id": "string", "station_id": "string", "date_range": "object"}, ["region_id", "station_id"]),
    "get_station_role_history": ("동일 대여소의 7·14·30일 군집·집중 시간·가중 연결 순위 변화", {"region_id": "string", "station_id": "string", "date_range": "object"}, ["region_id", "station_id"]),
    "get_role_candidates": ("분포 기반 네 가지 숨은 역할 후보와 판정 임계값", {"region_id": "string", "date_range": "object"}, ["region_id"]),
}
def _schema(name, description, fields, required):
    props = {}
    for key, kind in fields.items():
        if key == "date_range":
            props[key] = {"type": "object", "properties": {"date_start": {"type": "string"}, "date_end": {"type": "string"}}, "additionalProperties": False}
        elif key == "filters":
            props[key] = {"type": "object", "properties": {"node_limit": {"type": "integer"}}, "additionalProperties": False}
        elif key == "region_ids":
            props[key] = {"type": "array", "items": {"type": "string"}}
        else:
            props[key] = {"type": kind}
            if key=="region_id":props[key]["description"]="서울·대전의 앵커는 지하철역, 세종의 앵커는 BRT 정류장. 일반 버스 정류장과 구분."
    return {"type": "function", "function": {"name": name, "description": description,
            "parameters": {"type": "object", "properties": props, "required": required, "additionalProperties": False}}}
TOOLS = [_schema(name, *spec) for name, spec in TOOL_DEFINITIONS.items()]


def _region(value):
    rid = REGION_ALIASES.get(value, value)
    if isinstance(rid, str):
        rid = rid.lower()
    if rid not in REGIONS:
        raise ValueError("존재하지 않는 지역입니다.")
    return rid


def _dates(arguments):
    value = arguments.get("date_range") or {}
    if not isinstance(value, dict) or set(value) - {"date_start", "date_end"}:
        raise ValueError("분석 기간 형식이 올바르지 않습니다.")
    start, end = value.get("date_start"), value.get("date_end")
    for item in (start, end):
        if item is not None:
            date.fromisoformat(item)
    if start and end and start > end:
        raise ValueError("시작일이 종료일보다 늦습니다.")
    return start, end


def _top(value, default=5):
    n = default if value is None else value
    if type(n) is not int or not 1 <= n <= 20:
        raise ValueError("top_n은 1~20이어야 합니다.")
    return n


def _rack_evidence(result,name,region_id,start,end,station_id=None):
    if region_id!="seoul" or name not in {"get_station_details","get_site_planning","get_relocation_candidates"} or not result.get("available",True):
        return result
    if not start or not end:return result
    from backend.presentation.station_capacity import read
    racks=read(region_id,start,end,station_id if name=="get_station_details" else None)
    if name=="get_station_details":racks={k:v for k,v in racks.items() if k not in {"candidates","relocation"}}
    return {**result,"rack_context":racks}

def run_tool(name, arguments, context=None):
    """Return compact actual data. Invalid calls are explicit errors, never fabricated facts."""
    try:
        arguments = dict(arguments) if isinstance(arguments, dict) else arguments
        if context and isinstance(arguments, dict):
            station=context.get("selected_station")
            if station and "station_id" in TOOL_DEFINITIONS.get(name,("",{}))[1]:
                arguments["station_id"]=station["station_id"]
                arguments["region_id"]=station["region_id"]
            selected = context.get("region_ids", [])
            if name == "compare_region_patterns":
                from backend.presentation.individual import matches as full_matches
                if len(selected)==1 and full_matches(selected[0],context.get("date_start"),context.get("date_end")):
                    return {"available":False,"message":"도시별 전체 기간은 서로 달라 직접 비교하지 않습니다. 세 도시 비교는 전체 선택의 공통 2025-12 자료를 사용하세요."}
                ids = arguments.get("region_ids", selected)
                if any(_region(rid) not in selected for rid in ids):
                    raise ValueError("선택된 분석 도시 밖의 도구 호출입니다.")
            elif _region(arguments.get("region_id")) not in selected:
                raise ValueError("선택된 분석 도시 밖의 도구 호출입니다.")
            if "date_range" in TOOL_DEFINITIONS.get(name, ("",{}))[1]:
                arguments["date_range"] = {"date_start":context.get("date_start"), "date_end":context.get("date_end")}
        if name not in TOOL_DEFINITIONS or not isinstance(arguments, dict):
            raise ValueError("허용되지 않는 도구 또는 인자입니다.")
        allowed = set(TOOL_DEFINITIONS[name][1])
        if set(arguments) - allowed:
            raise ValueError("허용되지 않는 도구 인자가 있습니다.")
        if name == "compare_region_patterns":
            ids = arguments.get("region_ids")
            if not isinstance(ids, list) or not 1 <= len(ids) <= 4:
                raise ValueError("region_ids는 1~4개 지역 배열이어야 합니다.")
            ids = list(dict.fromkeys(_region(x) for x in ids))
            start, end = _dates(arguments)
            return real_data.compare(ids, start, end)
        region_id = _region(arguments.get("region_id"))
        if name == "get_connection_review":
            from backend.presentation.connection_review import tool
            return tool(region_id,*_dates(arguments))
        if name == "get_project_conclusion":
            from backend.research.conclusion_runtime import presentation
            return presentation().tool(region_id,*_dates(arguments),scope=arguments.get("scope"))
        if name == "get_advanced_research":
            from backend.research.advanced_runtime import presentation
            return presentation().tool(region_id,*_dates(arguments))
        if name == "get_method_validation":
            from backend.research.runtime import presentation
            start,end=_dates(arguments)
            return presentation().tool_report(region_id,start,end,arguments.get("anchor_name"),arguments.get("station_id"),_top(arguments.get("top_n")))
        if name == "get_centrality_ranking":
            metric=str(arguments.get("metric","")).lower().replace("page_rank","pagerank").replace("weighted_degree","weighted_out_degree")
            if metric not in METRICS:raise ValueError("허용되지 않는 중심성 지표입니다.")
            arguments={**arguments,"metric":metric}
        from backend.presentation.individual import tool as individual_tool
        try: individual_result=individual_tool(name,{**arguments,"region_id":region_id},context)
        except HTTPException as error:return {"available":False,"error":str(error.detail),"region_id":region_id,"period_start":(context or arguments.get("date_range") or {}).get("date_start"),"period_end":(context or arguments.get("date_range") or {}).get("date_end")}
        if individual_result is not None:
            if name=="get_centrality_ranking" and individual_result.get("available"):
                individual_result={**individual_result,"metric":arguments["metric"]}
            rs,re=_dates(arguments)
            return _rack_evidence(individual_result,name,region_id,rs,re,arguments.get("station_id"))
        if name == "get_city_monthly_trends":
            from backend.presentation.monthly_trends import read
            return read(region_id, arguments.get("year"))
        start, end = _dates(arguments)
        if context: start, end = context.get("date_start"), context.get("date_end")
        if name == "get_transit_demand_comparison":
            from backend.services.transit_demand import read
            result = read(region_id, start, end)
            if result.get("stations"):
                top = _top(arguments.get("top_n"), 10)
                result = {**result, "stations": result["stations"][:top], "returned_count": min(top, len(result["stations"]))}
            return result
        if name == "get_decision_evidence":
            from backend.services.decision_evidence import read
            try: result=read(region_id,start,end)
            except HTTPException as error:return {"available":False,"message":str(error.detail)}
            if not result.get("matches_selected_period"):
                return {"available":False,"message":"고정 검증 사례와 선택 기간이 다릅니다. 해당 기간의 일반 분석 도구를 사용하세요.","reference_start":result.get("period_start"),"reference_end":result.get("period_end")}
            result.pop("agent_evaluation",None)
            result.pop("sensitivity",None)
            for row in result.get("route_audit",[]):
                for route in row.get("routes",{}).values():route.pop("geometry",None)
            if result.get("pattern_case"):
                for row in result["pattern_case"]["stations"]:row.pop("hourly",None)
            return result
        if name in {"get_site_planning","get_relocation_candidates"}:
            from backend.services.planning import prepared
            try: result=prepared(region_id,start,end)
            except (HTTPException,ValueError) as error:
                return {"available":False,"message":str(getattr(error,"detail",error))}
            if name=="get_relocation_candidates":
                return _rack_evidence({**result.get("relocation",{}),"city":region_id,"period_start":start,"period_end":end},name,region_id,start,end)
            compact={k:result.get(k) for k in ("available","city","new_sites","new_site_count","population_basis","facility_count","source_provenance","assumptions")} | {"period_start":start,"period_end":end}
            if context and context.get("selected_candidates"):
                compact["selected_candidates"]=[r for r in context["selected_candidates"] if r["region_id"]==region_id]
                if compact["selected_candidates"]:compact["selected_scenario"]=context.get("selected_scenario")
            return _rack_evidence(compact,name,region_id,start,end)
        if name == "get_transit_linkage":
            from backend.services.precomputed import read
            from backend.services.periods import resolve
            start,end=resolve(region_id,start,end)
            try: result=read("transit_linkage",region_id,start,end)
            except HTTPException as error:
                return {"available":False,"error":str(error.detail),"period_start":start,"period_end":end}
            hours=result.get("hourly_station_linkage") or []
            return {"available":bool(hours),"city":region_id,"period_start":start,"period_end":end,
                    "goal_metrics":result.get("goal_metrics"),"hourly_station_linkage":hours,
                    "sources":result.get("sources",[]),"limitations":result.get("limitations",[]),
                    "message":"" if hours else "역 연계 시간대 자료 미확보"}
        if name in {"get_transit_vulnerability", "get_improvement_ranking"}:
            from backend.services.vulnerability import prepared
            try: result = prepared(region_id, start, end, top_n=_top(arguments.get("top_n")))
            except HTTPException as error:
                return {"error":str(error.detail),"available":False,"region_id":region_id,"period_start":start,"period_end":end}
            result=contextualize(result,region_id)
            result.pop("candidates", None)
            result["first_last_mile_candidates"]=result.get("first_last_mile_candidates",[])[:_top(arguments.get("top_n"))]
            return result
        if name == "get_region_overview":
            result = real_data.overview(region_id, start, end)
            result.pop("map_stations", None)
            return result
        if name == "get_station_details":
            station_id = arguments.get("station_id")
            if not isinstance(station_id, str) or not station_id:
                raise ValueError("station_id가 필요합니다.")
            item = next((s for s in real_data.region_stations(region_id, start, end) if s["station_id"] == station_id), None)
            if item is None:
                return {"available": False, "message": "대여소 ID가 확인되지 않았습니다.", "station_id": station_id}
            cluster = next((c for c in real_data.clusters(region_id, start, end)["clusters"] if c["station_id"] == station_id), None)
            return _rack_evidence({**real_data.source_meta(region_id), "available": True, "station": item, "cluster": cluster,
                    "observed_dates": real_data.observed_dates(region_id, start, end)},name,region_id,start,end,station_id)
        if name == "get_station_clusters":
            result = real_data.clusters(region_id, start, end)
            return {**result, "clusters": result["clusters"][:20], "returned_count": min(20, len(result["clusters"]))}
        if name == "get_cluster_stability":
            return real_data.cluster_stability(region_id, end, start)
        if name == "get_station_imbalance":
            result = real_data.imbalance_result(region_id, start, end)
            top = _top(arguments.get("top_n"))
            ranked = sorted(result["stations"], key=lambda x:(bool(x.get("imbalance_candidate")), abs(x["net_outflow"])), reverse=True)
            return {**result, "stations": ranked[:top], "returned_count": min(top, len(ranked))}
        if name == "get_hidden_hubs":
            result = real_data.hidden_hubs(region_id, start, end)
            top = _top(arguments.get("top_n"))
            return {**result, "candidates": result.get("candidates", [])[:top],
                    "returned_count": min(top, len(result.get("candidates", [])))}
        if name == "get_hidden_hub_validation":
            station_id = arguments.get("station_id")
            if not isinstance(station_id, str) or not station_id:
                raise ValueError("station_id가 필요합니다.")
            return real_data.hidden_hub_validation(region_id, station_id, end, start)
        if name == "get_station_role_history":
            station_id = arguments.get("station_id")
            if not isinstance(station_id, str) or not station_id:
                raise ValueError("station_id가 필요합니다.")
            return real_data.station_role_history(region_id, station_id, end, start)
        if name == "get_role_candidates":
            result = real_data.role_candidates(region_id, start, end)
            return {**result, "types": {key: rows[:5] for key, rows in result.get("types", {}).items()}}
        if name == "get_centrality_ranking":
            metric = str(arguments.get("metric", "")).lower().replace("page_rank", "pagerank").replace("weighted_degree", "weighted_in_degree")
            if metric not in METRICS:
                raise ValueError("metric은 pagerank, weighted_in_degree, weighted_out_degree, betweenness 중 하나여야 합니다.")
            # PageRank needs neither hidden-hub connections nor sampled betweenness.
            result = real_data.centrality_result(region_id, start, end, include_betweenness=metric != "pagerank")
            full_rows = result["rankings"] if metric == "pagerank" else real_data.hidden_hubs(region_id, start, end)["candidates"]
            rankings = sorted(full_rows, key=lambda x: x[metric], reverse=True)[:_top(arguments.get("top_n"))]
            usage = sorted((p for p in real_data.profiles(region_id, start, end) if p["rental_count"] is not None),
                           key=lambda p: p["rental_count"], reverse=True)
            usage_rank = {p["station_id"]: index for index, p in enumerate(usage, 1)}
            usage_count = {p["station_id"]: p["rental_count"] for p in usage}
            rankings = [{**row, **({"betweenness": None} if metric == "pagerank" else {}), "centrality_rank": index,
                         "rental_count": usage_count.get(row["station_id"]),
                         "usage_rank": usage_rank.get(row["station_id"])}
                        for index, row in enumerate(rankings, 1)]
            return {**result, "metric": metric, "rankings": rankings,
                    "period_start": (real_data.observed_dates(region_id, start, end) or [None])[0],
                    "period_end": (real_data.observed_dates(region_id, start, end) or [None])[-1]}
        if name == "get_network_analysis":
            filters = arguments.get("filters") or {}
            if not isinstance(filters, dict) or set(filters) - {"node_limit"}:
                raise ValueError("filters 형식이 올바르지 않습니다.")
            limit = filters.get("node_limit", 30)
            if limit not in (30, 40, 50):
                raise ValueError("node_limit은 30, 40, 50 중 하나여야 합니다.")
            result = real_data.network(region_id, start, end, limit)
            return {**result, "nodes": result["nodes"][:10], "edges": result["edges"][:20],
                    "returned_nodes": min(10, len(result["nodes"])), "returned_edges": min(20, len(result["edges"]))}
        if name == "find_similar_stations":
            station_id = arguments.get("station_id")
            if not isinstance(station_id, str) or not station_id:
                raise ValueError("station_id가 필요합니다.")
            result = real_data.similarity_result(region_id, station_id, start, end)
            return {**result, "similar": result["similar"][:_top(arguments.get("top_n"))]}
        if name == "get_data_availability":
            result = real_data.overview(region_id, start, end)
            return {k: result[k] for k in ("region_id", "region_name", "service_name", "sources",
                    "total_rentals", "annual_latest", "has_od", "coverage_note", "period_start", "period_end")}
    except (ValueError, TypeError) as exc:
        return {"error": str(exc)}
    return {"error": "허용되지 않는 도구입니다."}


def _report(question, answer, evidence):
    """Cards and charts are copied only from tool results, never from model prose."""
    findings, charts, sources, periods, algorithms, limitations, roles, recommendations = [], [], [], set(), set(), [], [], []
    for call in evidence:
        result = call["result"]
        if result.get("error"):
            continue
        if call["tool"]=="get_project_conclusion" and "전체기간" in question and "공통" not in question and result.get("scope")!="individual_full":
            limitations.append("공통10개월 참고 결과는 요청한 개별 전체기간 결론 본문에서 제외했습니다.")
            continue
        for source in result.get("sources", []):
            if source.get("dataset_name"):
                entry = {"dataset_name": source["dataset_name"], "source_url": source.get("source_url"),
                         "verification_status": source.get("verification_status")}
                if entry not in sources:
                    sources.append(entry)
        for field in ("period_start", "period_end"):
            if result.get(field):
                periods.add(result[field])
        if result.get("coverage_note"):
            limitations.append(result["coverage_note"])
        if result.get("message") and result.get("available") is False:
            limitations.append(result["message"])
        if call["tool"] == "get_connection_review" and result.get("available"):
            algorithms.add("observed gap-anchor OD; constrained endpoint permutation")
            limitations.extend(result.get("limitations",[]))
            sources.append({"dataset_name":"팀12.03 검증 첨부·12월 원본이력과 SQL 일별검산","source_url":None,"verification_status":"recomputed"})
            for c in result["cities"]:
                row=c["links"][0]
                for key,label,unit in [("morning","오전 동네→거점","건"),("evening","오후 거점→동네","건"),("morning_origin_total","동네 전체 오전출발","건"),("both_days","양방향 관측일","일")]:
                    findings.append({"label":row["station_id"]+" "+label,"value":row[key],"unit":unit})
                findings.append({"label":row["station_id"]+" 해당거점 방향 비율","value":row["morning_share"]*100,"unit":"%"})
            for row in result["routes"]:
                if row.get("before_minutes") is not None:
                    findings.append({"label":row["site_id"]+" 별도10개월 직접 도보 모델","value":row["before_minutes"],"unit":"분"})
                    findings.append({"label":row["site_id"]+" 별도10개월 자전거연계 모델","value":row["after_minutes"],"unit":"분"})
        if call["tool"] == "get_project_conclusion" and result.get("available"):
            algorithms.add("stored candidate and route validation")
            for city_packet in result.get("cities",[]):
                for row in city_packet.get("candidates",[]):
                    findings.append({"label":row["site_id"]+" 주변1km 관측 대여", "value":row["nearby_rentals_1000m"], "unit":"건", "region_id":city_packet["city"], "conclusion_fact":True})
                    route=row["route"]
                    findings.append({"label":row["site_id"]+" 기본 경로 모델 연결 여부(1=확인,0=미확인)","value":int(route["status"]=="model_connected"),"unit":"", "conclusion_fact":True})
                    if route.get("improvement_minutes") is not None:
                        findings.append({"label":row["site_id"]+" 기본 경로 도보 대비 모델 단축(음수=느림)","value":route["improvement_minutes"],"unit":"분", "conclusion_fact":True})
                    limitations.append(row["action"])
            limitations.extend(result.get("limitations",[]))
        elif call["tool"] == "get_method_validation" and result.get("available"):
            if result.get("scope")=="individual_full":
                algorithms.update(("candidate method comparison","one-to-one spatial recovery"))
                summary=result.get("summary",{})
                for key,label in (("strict","전체 기간 간격 유지 탐색 최고"),("diagnostic","전체 기간50m간격 진단 최고")):
                    if summary.get(key):findings.append({"label":label,"value":summary[key]["hits"],"unit":"곳","region_id":result["city"]})
            else:algorithms.update(("parameter sensitivity","one-to-one spatial recovery","city median demand quadrants"))
            limitations.extend(result.get("limitations",[]))
            high=next((r for r in result.get("original_recovery",[]) if r["fold"]=="high_usage"),None)
            if high:
                findings.append({"label":"상위 이용 가림 복구 / "+str(high["target_count"])+"곳","value":high["hits"],"unit":"곳","region_id":result["city"]})
            matrix=result.get("matrix",{})
            if matrix.get("available"):
                findings.append({"label":"대중교통 높음·자전거 낮음 점검 역","value":matrix["counts"]["high_low"],"unit":"역","region_id":result["city"]})
            for row in result.get("anchor_reviews",[])[:3]:
                recommendations.append({"feature":row["anchor_name"]+" 연계 여건 점검",
                    "evidence":"같은 월 승하차 "+str(row["transit_total"])+"명, 주변 자전거 활동 "+str(row["bike_activity"])+"건",
                    "action":"주변 대여소·접근 경로·운영 조건을 현장 확인하세요.",
                    "value":"설치 필요나 미충족 수요를 확정하지 않는 검토 근거입니다.",
                    "validation":"실제 환승·재고·설치 가능성은 미검증입니다."})
        elif call["tool"] == "get_decision_evidence" and result.get("available"):
            algorithms.update(("PageRank","Cosine similarity","projected buffer union","OSM route audit"))
            city=result["city"]
            union=result["top3_union"]
            findings.append({"label":"후보3곳 중복 제거 추가 면적","value":union["added_area_m2"],"unit":"m²","region_id":city})
            findings.append({"label":"후보 간 중복 면적","value":union["overlap_area_m2"],"unit":"m²","region_id":city})
            for row in result.get("top3",[]):
                findings.append({"label":row["site_id"]+" 주변1km 관측 대여","value":row["nearby_rentals_1000m"],"unit":"건","region_id":city})
                recommendations.append({"feature":row["site_id"]+" 신규 설치 검토","evidence":row["selection_reason"],
                    "action":"부지·보도 폭·출입구·통행 장벽과 설치 비용을 현장 확인하세요.",
                    "value":"공간 모델상 검토 우선순위이며 신규 수요 예측이 아닙니다.",
                    "validation":" · ".join(row["feasibility_unchecked"])})
            limitations.extend([result["planning_scope"],result["cluster_decision"],result["transfer_audit"]["message"]])
        elif call["tool"] == "get_site_planning":
            algorithms.add("500m grid + district population density + facility/nearby demand ranking")
            limitations.extend(result.get("assumptions") or [])
            if result.get("new_site_count") is not None:
                findings.append({"label":"신규 입지 검토 격자","value":result["new_site_count"],"unit":"개","region_id":result["city"]})
        elif call["tool"] == "get_relocation_candidates":
            algorithms.add("observed hourly net rentals; inventory unavailable")
            limitations.append(result.get("message","재고 미확보: 재배치 수량 제안 불가"))
            for row in result.get("items",[])[:3]:
                findings.append({"label":row["station_id"]+" 관측 순유출","value":row["net_outflow"],"unit":"건","region_id":result["city"]})
        elif call["tool"] == "get_transit_linkage":
            algorithms.add("verified OD endpoint within city-specific anchor 300m; precomputed lookup")
            limitations.extend(result.get("limitations",[]))
            hours=result.get("hourly_station_linkage") or []
            if hours:
                peak=max(hours,key=lambda h:h["linked_count"])
                findings.extend([
                    {"label":anchor_name(result.get("city"))+" 앵커 연계 이동 최다 시각","value":peak["hour"],"unit":"시","region_id":result["city"]},
                    {"label":"최다 시각 "+anchor_name(result.get("city"))+" 앵커 연계 이동","value":peak["linked_count"],"unit":"건","region_id":result["city"]},
                    {"label":"최다 시각 "+anchor_name(result.get("city"))+" 앵커 연계 비중","value":peak["linkage_share"]*100,"unit":"%","region_id":result["city"]}])
        elif call["tool"] in {"get_transit_vulnerability","get_improvement_ranking"}:
            algorithms.add("haversine + projected buffer union + empirical percentile ranking")
            limitations.extend(result.get("limitations",[]))
            if result.get("available"):
                findings.append({"label": anchor_name(result.get("city"))+"(앵커) 500m 밖 실제 이용 후보", "value":result["candidate_count"], "unit":"개","region_id":result["city"]})
                for row in result.get("ranking",[])[:3]:
                    findings.append({"label":row["station_id"]+" "+distance_label(result.get("city")), "value":row["nearest_stop_distance_m"], "unit":"m","region_id":result["city"]})
                    findings.append({"label":row["station_id"]+" 실제 대여", "value":row["rental_count"], "unit":"건","region_id":result["city"]})
                    recommendations.append({"feature":"연계 취약 검토 후보", "evidence":row["station_id"]+" / "+str(row["nearest_stop_distance_m"])+"m",
                        "action":"미수집 노선·실제 보행 경로·시설 접근성을 현장 확인하세요.", "expected_value":"검토 대상의 우선순위 참고", "additional_validation":"실제 환승·운영효과 자료 필요"})
        elif call["tool"] == "get_region_overview":
            if result.get("total_rentals") is not None:
                findings.append({"label": result["region_name"] + " 이용 건수", "value": result["total_rentals"],
                                 "unit": "건", "region_id": result["region_id"]})
            elif result.get("annual_latest"):
                annual = result["annual_latest"]
                findings.append({"label": result["region_name"] + " 연간 이용량", "value": annual["rental_count"],
                                 "unit": "건", "region_id": result["region_id"], "period": str(annual["year"])})
            if result.get("observed_dates"):
                findings.append({"label":result["region_name"]+" 실제 관측일수","value":len(set(result["observed_dates"])),"unit":"일"})
            for extreme in daily_extrema([call]):
                label = "일별 최대" if extreme["kind"] == "maximum" else "일별 최소"
                findings.append({"label":result["region_name"]+" "+label+" ("+", ".join(extreme["dates"])+")",
                                 "value":extreme["value"],"unit":"건"})
            if result.get("daily"):
                charts.append({"title": result["region_name"] + " 관측일 이용량", "kind": "daily", "points": result["daily"]})
        elif call["tool"] == "get_centrality_ranking" and result.get("available"):
            metric = result["metric"]
            algorithms.add(metric)
            if result["rankings"]:
                top = result["rankings"][0]
                findings.append({"label": top["station_id"] + " " + metric, "value": top[metric],
                                 "unit": "지표", "region_id": call["arguments"].get("region_id", "")})
                recommendations.append({"feature": metric + " 상위 연결 대여소",
                    "evidence": top["station_id"] + " / " + metric + " " + str(top[metric]),
                    "action": "해당 대여소의 운영 현황을 우선 모니터링하세요.",
                    "value": "연결 구조상 중요한 지점을 검토할 수 있습니다.",
                    "validation": "실제 재고와 장기간 이용 기록으로 운영 효과를 추가 검증해야 합니다."})
            charts.append({"title": result["rankings"][0]["station_id"] + " 등 " + metric + " 순위" if result["rankings"] else metric,
                           "kind": "ranking", "metric": metric,
                           "points": [{"station_id": row["station_id"], "station_name": row["station_name"], "value": row[metric]}
                                      for row in result["rankings"]]})
        elif call["tool"] == "get_station_clusters" and result.get("available"):
            algorithms.add("K-means")
            roles.extend({"station_id": c["station_id"], "role": c["role"], "cluster_id": c["cluster_id"]}
                         for c in result.get("clusters", [])[:5] if c.get("role"))
        elif call["tool"] == "get_cluster_stability" and result.get("available"):
            algorithms.add("Adjusted Rand Index")
            limitations.extend(window["confidence_warning"] for window in result.get("windows", []) if window.get("confidence_warning"))
        elif call["tool"] == "get_station_imbalance" and result.get("available"):
            algorithms.add("rental-return imbalance")
            if result.get("stations"):
                top = result["stations"][0]
                findings.append({"label": top["station_id"] + " 순유출", "value": top["net_outflow"],
                                 "unit": "건", "region_id": call["arguments"].get("region_id", "")})
                limitations.append(result["message"])
                recommendations.append({"feature":top["station_id"]+" 대여·반납 방향성 검토",
                    "evidence":"순유출 "+str(top["net_outflow"])+"건",
                    "action":"시간대별 대여·반납과 현장 재고를 함께 관찰하세요.",
                    "value":"불균형이 반복되는 시간과 원인을 추가 조사할 수 있습니다.",
                    "validation":"관측 불균형만으로 재고 부족이나 재배치 효과를 확정할 수 없습니다."})
        elif call["tool"] == "get_hidden_hubs" and result.get("available"):
            for row in result.get("candidates", [])[:3]:
                if not row.get("candidate"): continue
                findings.extend([
                    {"label":row["station_id"]+" 이용량 순위","value":row["usage_rank"],"unit":"위"},
                    {"label":row["station_id"]+" PageRank 순위","value":row["pagerank_rank"],"unit":"위"}])
                recommendations.append({"feature":row["station_id"]+" 연결 중요도 검토",
                    "evidence":"이용량 "+str(row["usage_rank"])+"위 / PageRank "+str(row["pagerank_rank"])+"위",
                    "action":"상위 OD 연결과 현장 운영 상황을 함께 확인하세요.",
                    "value":"이용량만으로 놓칠 수 있는 대여소를 검토합니다.",
                    "validation":"관측 기간 반복성, 실제 재고·재배치 자료가 필요합니다."})
            algorithms.update(("PageRank", "betweenness centrality", "usage-centrality rank gap"))
            limitations.append(result["message"])
        elif call["tool"] == "get_hidden_hub_validation" and result.get("available"):
            algorithms.update(("PageRank", "period sensitivity", "usage-centrality rank gap"))
            detail = result["metrics"]
            findings.append({"label": result["station"]["station_id"] + " PageRank 순위", "value": detail["pagerank_rank"],
                             "unit": "위", "region_id": call["arguments"].get("region_id", ""),
                             "period": result.get("period_end")})
            limitations.extend(result.get("limitations", []))
        elif call["tool"] == "get_station_role_history" and result.get("available"):
            for window in result.get("windows", []):
                if window.get("rental_count") is not None:
                    findings.append({"label":result["station_id"]+" "+str(window["days"])+"일 창 대여",
                        "value":window["rental_count"], "unit":"건"})
                if window.get("confidence_warning"): limitations.append(window["confidence_warning"])
            recommendations.append({"feature":result["station_id"]+" 기간별 역할 검토",
                "evidence":"7·14·30일 관측 창의 실제 이용량·집중 시간·연결 순위 비교",
                "action":"일시적인 변화인지 추가 기간 자료로 확인하세요.",
                "value":"단기간 결과를 장기 역할로 단정하지 않도록 돕습니다.",
                "validation":"군집 품질과 각 창의 실제 관측 일수를 함께 확인해야 합니다."})
            algorithms.update(("K-means period comparison", "weighted degree rank change"))
            limitations.append(result["message"])
        elif call["tool"] == "get_role_candidates" and result.get("available"):
            algorithms.update(("empirical percentile thresholds", "hidden role classification"))
            labels = {"low_usage_high_connectivity": "저이용·고연결 후보", "persistent_imbalance": "지속 불균형 후보",
                      "time_concentrated": "시간대 집중 후보", "role_changed": "기간 역할 변화 후보"}
            for key, count in result.get("counts", {}).items():
                findings.append({"label": labels.get(key, key), "value": count, "unit": "개",
                                 "region_id": call["arguments"].get("region_id", "")})
            limitations.append(result["message"])
        elif call["tool"] == "find_similar_stations" and result.get("available"):
            algorithms.add("cosine similarity")
            for row in result.get("similar", [])[:5]:
                findings.append({"label":row["station_id"]+" 코사인 유사도","value":row["score"],"unit":"지표"})
                if row.get("rental_count") is not None:
                    findings.append({"label":row["station_id"]+" 대여","value":row["rental_count"],"unit":"건"})
        elif call["tool"] == "get_station_details" and result.get("available"):
            station = result["station"]
            for field, label in (("rental_count","대여"),("return_count","반납"),("net_outflow","순유출")):
                if station.get(field) is not None:
                    findings.append({"label":station["station_id"]+" "+label,"value":station[field],"unit":"건"})
            if result.get("observed_dates"):
                findings.append({"label":station["station_id"]+" 실제 관측일수","value":len(set(result["observed_dates"])),"unit":"일"})
                periods.update((min(result["observed_dates"]),max(result["observed_dates"])))
            cluster = result.get("cluster")
            if cluster and cluster.get("role"):
                roles.append({"station_id": result["station"]["station_id"], "role": cluster["role"],
                              "cluster_id": cluster["cluster_id"]})
        elif call["tool"] == "get_network_analysis" and result.get("available"):
            algorithms.add("directed OD graph")
        elif call["tool"] == "get_data_availability":
            if result.get("annual_latest"):
                annual = result["annual_latest"]
                findings.append({"label": result["region_name"] + " 연간 이용량", "value": annual["rental_count"],
                                 "unit": "건", "region_id": result["region_id"], "period": str(annual["year"])})
        elif call["tool"] == "compare_region_patterns":
            algorithms.add("normalized hourly and weekday shares")
            limitations.extend(result.get("limitations", []))
            for row in result.get("regions", []):
                hourly = row.get("hourly")
                if hourly and sum(hourly):
                    hour = hourly.index(max(hourly))
                    findings.append({"label":row["region_name"]+" 대여 집중 시각","value":hour,"unit":"시","region_id":row["region_id"]})
                    findings.append({"label":row["region_name"]+" 집중 시각 비중","value":round(max(hourly)/sum(hourly)*100,2),"unit":"%","region_id":row["region_id"]})
                for source in row.get("sources", []):
                    entry = {"dataset_name": source.get("dataset_name"), "source_url": source.get("source_url"),
                             "verification_status": source.get("verification_status")}
                    if entry["dataset_name"] and entry not in sources:
                        sources.append(entry)
                for field in ("period_start", "period_end"):
                    if row.get(field):
                        periods.add(row[field])
                if row.get("total_rentals") is not None:
                    findings.append({"label": row["region_name"] + " 이용 건수", "value": row["total_rentals"],
                                     "unit": "건", "region_id": row["region_id"]})
    if any(c["tool"] == "get_centrality_ranking" for c in evidence):
        limitations.append("중심성은 이용량과 다른 지표입니다. 전체 비교는 공통 2025년12월이며 개별 분석은 해당 도시의 선택 전체 기간입니다.")
    if not evidence:
        limitations.append("분석 도구 결과가 없어 사실 기반 보고서를 만들 수 없습니다.")
    comparisons = []
    for call in evidence:
        if call["tool"] != "get_station_details" or not call["result"].get("available"):
            continue
        station = call["result"]["station"]
        for rank_call in evidence:
            if rank_call["tool"] != "get_centrality_ranking" or not rank_call["result"].get("available"):
                continue
            match = next((x for x in rank_call["result"]["rankings"] if x["station_id"] == station["station_id"]), None)
            if match:
                comparisons.append({"station_id": station["station_id"], "station_name": station.get("station_name"),
                                    "rental_count": station.get("rental_count"),
                                    "metric": rank_call["result"]["metric"],
                                    "centrality": match[rank_call["result"]["metric"]],
                                    "centrality_rank": match.get("centrality_rank"),
                                    "usage_rank": match.get("usage_rank"),
                                    "rank_gap": (match["usage_rank"] - match["centrality_rank"])
                                                if match.get("usage_rank") is not None else None})
                break
    comparisons = list({x["station_id"]: x for x in comparisons}.values())
    if len(comparisons) >= 2 and any(x.get("rank_gap") is not None for x in comparisons):
        charts.append({"title": "이용량 순위 − 중심성 순위", "kind": "ranking", "metric": "rank_gap",
                       "points": [{"station_id": x["station_id"], "value": x["rank_gap"]}
                                  for x in comparisons if x["rank_gap"] is not None]})
    if any(e.get("tool") in {"get_transit_vulnerability","get_improvement_ranking","get_transit_linkage"} for e in evidence):
        limitations.append("앵커(지하철역/BRT)와의 직선거리·버퍼 시나리오일 뿐 실제 보행·환승·운영 개선 효과가 아닙니다.")
    findings = list({(x["label"], x["value"], x["unit"]): x for x in findings}.values())
    if "결론" in question:findings.sort(key=lambda x:not x.get("conclusion_fact",False))
    charts = list({(x["kind"], x["title"]): x for x in charts}.values())
    roles = list({x["station_id"]: x for x in roles}.values())
    recommendations = list({x["evidence"]: x for x in recommendations}.values())
    return {"question_summary": question, "key_findings": findings, "evidence": evidence,
            "algorithms": sorted(algorithms), "station_roles": roles,
            "recommendations": recommendations, "limitations": list(dict.fromkeys(limitations)),
            "sources": sources, "periods": sorted(periods), "charts": charts, "station_comparison": comparisons,
            "interpretation": answer}


def _numeric_grounding(answer, evidence):
    return numeric_grounding(answer, evidence)

def _station_grounding(answer, evidence):
    ids = set()
    def collect(value):
        if isinstance(value, dict):
            for child in value.values(): collect(child)
        elif isinstance(value, list):
            for child in value: collect(child)
        elif isinstance(value, str):
            ids.update(x.upper() for x in re.findall(r"ST-?\d+", value, flags=re.IGNORECASE))
    for item in evidence: collect(item.get("result"))
    stated = set(x.upper() for x in re.findall(r"ST-?\d+", answer, flags=re.IGNORECASE))
    missing = sorted(stated - ids)
    return {"passed": not missing, "unmatched_station_ids": missing}

def anchor_population_grounding(answer,evidence):
    excluded=any(e.get("tool")=="get_site_planning" and e.get("result",{}).get("city")=="sejong" and "제외" in e.get("result",{}).get("population_basis","") for e in evidence)
    invalid=bool(excluded and re.search(r"(?:행정구|구 단위|시 단위)\s*밀도(?:만|를)?\s*사용(?:했|합|하였)",answer))
    return {"passed":not invalid,"reason":"세종 인구밀도는 제외했으며 행정구 밀도로 대체하지 않음" if invalid else None}


def finalize_answer(question, answer, evidence, context=None, finish_reason=None, fallback_reason=None):
    """Withhold unsupported model prose; retain it separately for inspection."""
    answer=anchor_presentation.scope_answer(answer,evidence)
    grounding = _numeric_grounding(answer,evidence)
    station_check = _station_grounding(answer,evidence)
    semantic = extrema_grounding(answer,evidence)
    population_validation=anchor_population_grounding(answer,evidence)
    from backend.agents.decision_checks import check as decision_check
    decision_validation=decision_check(answer,evidence)
    if not decision_validation["passed"]:
        semantic["passed"]=False
        semantic.setdefault("unsupported_claims",[]).extend(decision_validation["unsupported_claims"])
    if not population_validation["passed"]:
        semantic["passed"]=False
        semantic.setdefault("unsupported_claims",[]).append({"reason":population_validation["reason"]})
    from backend.agents.completion_runtime import checks as completion_checks
    completion_validation=completion_checks().check(answer,evidence,context)
    if not completion_validation["passed"]:
        semantic["passed"]=False
        semantic.setdefault("unsupported_claims",[]).extend(completion_validation["unsupported_claims"])
    report = _report(question,answer,evidence)
    held = not grounding["passed"] or not station_check["passed"] or not semantic["passed"] or finish_reason == "length" or bool(fallback_reason)
    original = answer
    if held:
        from importlib import reload
        from backend.agents import plain_summary
        answer = reload(plain_summary).summarize(report,evidence,context)
        report = _report(question,answer,evidence)
        report["limitations"].append("Solar 최종 요약 상태: "+fallback_reason if fallback_reason else "Solar 원문은 수치·대여소·일별 극값 또는 종료 상태 검증을 통과하지 못해 보류했습니다. 기본 본문은 실제 도구 값 요약입니다.")
    return {"answer":answer,"solar_answer":original if held and original else None,
            "answer_basis":"tool_summary" if held else "solar_interpretation",
            "report":report,"grounding_validation":grounding,"station_validation":station_check,"semantic_validation":semantic,
            "anchor_population_validation":population_validation,"decision_validation":decision_validation,"completion_validation":completion_validation,"analysis_context":context, "model_finish_reason":finish_reason,"fallback_reason":fallback_reason}

def chat(question, context=None):
    if not isinstance(question, str) or not question.strip() or len(question) > 2000:
        raise HTTPException(400, "질문은 1~2000자로 입력하세요.")
    import importlib
    from pathlib import Path
    from backend.agents import question_scope as scope_module
    stamp=Path(scope_module.__file__).stat().st_mtime_ns
    if getattr(scope_module,"_source_stamp",None)!=stamp:
        scope_module=importlib.reload(scope_module);scope_module._source_stamp=stamp
    guidance=scope_module.guidance
    status, explanation = scope_module.assess(question, context)
    if status != "supported":
        return guidance(status, explanation, _report(question, "", []), context)
    if not os.getenv("UPSTAGE_API_KEY"):
        raise HTTPException(503, "UPSTAGE_API_KEY가 없습니다. .env에 설정하세요.")
    if context:
        from backend.services.periods import resolve
        ids = list(dict.fromkeys(_region(rid) for rid in context.get("region_ids", [])))
        if not ids: raise HTTPException(400, "분석 대상 도시를 지정하세요.")
        from backend.presentation.individual import matches as individual_matches
        individual=len(ids)==1 and individual_matches(ids[0],context.get("date_start"),context.get("date_end"))
        start,end=(context["date_start"],context["date_end"]) if individual else resolve("all" if len(ids)>1 else ids[0],context.get("date_start"),context.get("date_end"))
        if context.get("selected_station") or context.get("selected_candidates"):
            from backend.presentation.selection import selection_context
            candidates=context.get("selected_candidates") or []
            raw={"station":context.get("selected_station"),
                 "candidate_city":candidates[0].get("region_id") if candidates else None,
                 "candidate_ids":[r.get("site_id") for r in candidates]}
            try:
                if individual:
                    from backend.presentation.individual import context as individual_context
                    context=individual_context(ids[0],start,end,raw)
                else:context=selection_context("all" if len(ids)>1 else ids[0],start,end,raw)
            except ValueError as error:raise HTTPException(422,str(error))
        else:context={**context,"region_ids":ids,"date_start":start,"date_end":end}
    individual = bool(context) and individual
    client = OpenAI(api_key=os.environ["UPSTAGE_API_KEY"], base_url="https://api.upstage.ai/v1",
                    timeout=20.0, max_retries=0)
    prompt = ("서울·대전·세종 공공자전거 분석가입니다. 질문에 맞는 실제 도구를 먼저 호출하세요. 적합한 도구가 없으면 억지로 관련 없는 도구를 선택하지 말고 도구 호출 없이 응답하세요. 질문의 요청 지표를 다른 지표로 바꿔 답하거나 자료 없는 수치·원인을 추측하지 마세요. 방법 검증·재발견·민감도·반복 후보·수요 사분면·연계 여건 점검 역 질문에는 get_method_validation을 사용하세요. 상위 이용 가림 실패를 검증 성공으로 말하지 말고, 공간 조건 후속 코호트는 같은 월의 탐색적 평가임을 구분하세요. 사분면의 높은 승하차/낮은 자전거 활동을 신규 설치 필요나 실제 미충족 수요로 단정하지 마세요. 후보3곳 근거·도로망 검증·알고리즘 판단 사례 질문은 get_decision_evidence를 사용하세요. 실제 환승 여부 컬럼의 공식 정의는 미확인이고 세종 N코드를 실제 비환승으로 확정하지 마세요.  도시별 앵커는 서울·대전 지하철역, 세종 BRT 정류장입니다. 세종 신규 입지의 인구밀도는 열과 점수에서 완전히 제외했으며 행정구·시 전체 밀도로 대체하지 않았습니다.  일반 버스 포함 500m 기준은 보조 지표이며 새 후보 수·800~1500m 구간·접근 공백 보완율을 이전 기준과 혼동하지 마세요. "
              "전체 도시 비교는 2025년12월이고 개별 도시 분석은 화면에 고정된 전체 관측기간입니다. 각 도구 반환의 실제 기간과 공간 연결 누락을 명시하세요. 대전은 개별 Trip, "
               "세종 상세이력에2026-05 공식 위치 마스터를 ID 연결했습니다. 과거 좌표 동일성은 미검증이며 미매칭 ID는 제외합니다. 선택 기간의 도구 반환값을 우선하세요. get_method_validation은전체도시선택이면공통12월,개별도시선택이면그도시의보유전체기간결과를사용하세요. 반환되지않은기간의실험수치를대체하지마세요. separate_method_experiment가반환된경우6월개발·7월평가의 별도 실험입니다. 기본12월 결과와 수치를 섞거나 운영 추천 정확도가 입증됐다고 설명하지 마세요. get_city_monthly_trends는 별도의 도시별 장기 자료이므로 해당 도구의 display_start/display_end와 selected_year를 명시하고 선택된 12월 공통 결과와 합산하거나 도시 간 비교하지 마세요. 개별 전체 기간이 지정되면 전체 기간 사전 집계 도구를 사용하고 공통12월로 대체하지 마세요. 질문이 공통12월의 동네와 역 사이 실제 이동·양방향반복구간·도착지교환 기준을 묻는다면 get_connection_review를 사용하세요. 이 도구 경로부분은 별도공통10개월 모델이므로12월 실측으로 부르지마세요. 질문이 분석 결론·연결 경로·후보의 시간상 이점을 묻는다면 get_project_conclusion을 먼저 선택하고 scope=individual로 지정하세요. 사용자가 공통10개월을 명시한 때에만 scope=common을 선택하세요. 원래 점수순과 별도 경로 검토 순서를 구분하세요. 관측 날짜는 불연속일 수 있습니다. "
              "기존 후보가5개 미만이면 점수를 우수성으로 해석하지 말고 거리·실제 수요 근거를 우선하세요. 신규 입지·대여소 없는 지역 질문은 get_site_planning, 재배치는 get_relocation_candidates를 사용하세요. 구 단위 인구밀도를 실측 격자인구로 말하지 말고 재고 없이 재배치 수량을 생성하지 마세요. rack_context는팀업로드2025년12월거치대스냅샷이며실제재고가아닙니다. 다른관측기간에사용할때시설시점차이를명시하고거치대당대여량으로부족·증설필요를단정하지마세요. 역 연계 시간대 질문에는 get_transit_linkage를 사용하고 linked_count 최대 시간과 linkage_share 최대 시간을 구분하세요. 대중교통 연계 취약 질문에는 get_transit_vulnerability 또는 get_improvement_ranking을 사용하세요. 정류장 데이터 미확보는 분석 불가이며 공간 버퍼 시나리오를 실제 환승률·운영 개선 효과로 말하지 마세요. "
              "거리를 언급할 때는 앵커 유형(서울·대전=지하철역, 세종=BRT 정류장)을 명시하고, 정류장 단독 표기로 앵커를 지칭하지 마세요. 서울·대전은 최근접 지하철역(앵커) 거리, 세종은 최근접 BRT 정류장(앵커) 거리로 표현하세요. 직선거리·버퍼 도구는 공간 시나리오임을 명시하고, get_project_conclusion의 경로는 현재 OSRM 도로망 모델임을 명시하세요. 두 방법을 같은 것으로 서술하지 말고 실제 환승 효과와 구분하세요. 일반 버스 정류장 보조 지표는 명시적으로 구분하세요. 도구 수치와 대여소 ID를 그대로 인용하고 없는 값을 만들지 마세요. 일별 최대·최소는 daily 배열 전체를 비교해 날짜와 건수를 함께 인용하세요. 실제 관측일수는 observed_dates의 고유 날짜 수입니다. "
              "관측 사실·해석·운영 제안을 분리한 한국어 답변을 작성하세요. "
              "재고·재배치 자료가 없으므로 부족이나 재배치 필요를 단정하지 말고 PageRank를 환승의 증거로 단정하지 마세요. "
              "불균형은 대여-반납 관측값으로, 군집 안정성은 공통 대여소 ARI로만 설명하세요. "
              "답변은 핵심 발견, 분석 대상 및 기간, 실제 수치와 근거, 숨은 역할 판단 이유, 운영상 검토 조치, 추가 검증, 데이터 출처와 한계 순서로 구성하세요. "
              "중복 없이 짧은 한국어 문장 7개 안팎으로 답하고 대여소 사례는 최대 3개, 긴 표·목록은 쓰지 마세요. 도구 오류나 자료 부족이면 불가능한 분석을 명시하세요. 후보 flag가 true인 행만 후보로 설명하고, 관측일이 요청 창보다 짧으면 그 한계를 명시하세요. K-means는 이용 패턴이며 네트워크 연결 역할은 별도 중심성으로 판단하세요.")
    if context:
        prompt += " 화면에서 고정한 분석 조건(도구 인자보다 우선): " + json.dumps(context, ensure_ascii=False) + ". 다른 도시나 기간을 조회하지 마세요. selected_station은 질문 표현과 관계없이 분석 대상입니다. selected_candidates는 서버가 현재 기간의 실제 후보 풀과 대조한 선택이며 선택 후보 질문은 get_site_planning으로 근거를 조회하세요. selected_scenario는 사전 계산 공간 버퍼 결과이며 실제 운영 효과로 단정하지 마세요."
    messages = [{"role": "system", "content": prompt}, {"role": "user", "content": question}]
    from backend.agents.completion_runtime import checks as completion_checks
    model_json=completion_checks().model_json
    evidence, usage = [], {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    started = time.monotonic()
    audit = CallAudit(os.getenv("UPSTAGE_MODEL", "solar-mini4"))
    phase = "tool_selection"
    def failure(code, message):
        accounting = audit.summary()
        if phase == "final_answer" and evidence:
            result = finalize_answer(question, "", evidence, context, fallback_reason=message)
            return {**result, **accounting, "evidence":evidence, "model":audit.calls[0].get("model"),
                    "llm_status":"incomplete", "provider_error_code":code}
        raise HTTPException(code, {"message":message,**accounting,"evidence":evidence,"llm_status":"failed"})
    try:
        if len(json.dumps({"messages":messages,"tools":TOOLS},ensure_ascii=False).encode())>100000:
            return failure(413,"질문과 분석 조건이 AI 입력 예산을 초과했습니다. 분석 조건을 줄여 주세요.")
        completion = audit.complete(client, "tool_selection", messages=messages, tools=TOOLS, tool_choice="auto", max_tokens=550)
        if completion.usage:
            for key in usage: usage[key] += getattr(completion.usage, key, 0) or 0
        reply = completion.choices[0].message
        if not reply.tool_calls:
            result=guidance("needs_clarification", "이 질문에 맞는 분석 도구를 선택하지 못했습니다. 대여·반납, 연결 중요도, 개선 후보 중 확인할 항목을 구체적으로 입력해 주세요.", _report(question,"",[]),context)
            return {**result, **audit.summary(), "llm_status":"no_matching_tool"}
        messages.append(reply.model_dump(exclude_none=True))
        for call in reply.tool_calls:
            try: args = json.loads(call.function.arguments or "{}")
            except json.JSONDecodeError: args = {}
            if context and "date_range" in TOOL_DEFINITIONS.get(call.function.name, ("",{}))[1]:
                args["date_range"] = {"date_start":context["date_start"], "date_end":context["date_end"]}
            if call.function.name=="get_project_conclusion" and re.search(r"공통\\s*10\\s*개월",question):
                args["scope"]="common"
            tool_started = time.monotonic()
            result = run_tool(call.function.name, args, context) if len(evidence) < 5 else {"error": "도구 호출 횟수 제한"}
            if len(evidence) < 5:
                evidence.append({"tool": call.function.name, "arguments": args, "result": result, "initiator": "solar", "execution_seconds":round(time.monotonic()-tool_started,3)})
            messages.append({"role": "tool", "tool_call_id": call.id, "content": model_json(call.function.name,result)})
        ids = list(dict.fromkeys(REGION_ALIASES[word] for word in REGION_ALIASES if word in question))
        if context: ids = context["region_ids"]
        if not ids:
            ids = [e["arguments"].get("region_id") for e in evidence if e["arguments"].get("region_id") in REGIONS][:1]
        dates = re.findall(r"\d{4}-\d{2}-\d{2}", question)
        date_range = {"date_start": dates[0], "date_end": dates[1]} if len(dates) > 1 else ({"date_start": dates[0], "date_end": dates[0]} if dates else {})
        if context:
            date_range = {"date_start":context["date_start"], "date_end":context["date_end"]}
        def ensure(name, args):
            if len(evidence) >= 8 or any(e["tool"] == name and not e["result"].get("error")
                and REGION_ALIASES.get(e["arguments"].get("region_id"), e["arguments"].get("region_id")) == args.get("region_id")
                and (not date_range or e["arguments"].get("date_range", {}) == date_range)
                and (name != "get_station_details" or e["arguments"].get("station_id") == args.get("station_id"))
                and (name != "get_centrality_ranking" or e["result"].get("metric") == args.get("metric"))
                and (name != "get_project_conclusion" or e["result"].get("scope") == ("individual_full" if args.get("scope")=="individual" else "common_multi_month"))
                and (name != "compare_region_patterns" or e["arguments"].get("region_ids") == args.get("region_ids"))
                for e in evidence):
                return
            if time.monotonic()-started >= 40:
                return
            tool_started = time.monotonic()
            result = run_tool(name, args, context)
            evidence.append({"tool": name, "arguments": args, "result": result, "initiator": "metric_guard", "execution_seconds":round(time.monotonic()-tool_started,3)})
            messages.append({"role": "system", "content": "필수 지표 검증 결과 " + name + ": " + model_json(name,result)})
        if len(ids) >= 2 and ("비교" in question or "차이" in question):
            ensure("compare_region_patterns", {"region_ids": ids[:4], "date_range": date_range})
        for rid in ids[:2]:
            if individual and "결론" in question and "공통" not in question:
                ensure("get_project_conclusion", {"region_id":rid,"scope":"individual","date_range":date_range})
            if any(word in question for word in ("PageRank", "페이지랭크", "중심성", "연결 거점", "거점")):
                metric = "betweenness" if "매개" in question else "pagerank"
                ensure("get_centrality_ranking", {"region_id": rid, "metric": metric, "top_n": 5, "date_range": date_range})
            if "군집" in question:
                ensure("get_station_clusters", {"region_id": rid, "date_range": date_range})
            if "군집" in question and any(word in question for word in ("기간", "안정", "달라")):
                ensure("get_cluster_stability", {"region_id": rid, "date_range": date_range})
            if any(word in question for word in ("불균형", "순유출", "대여·반납", "대여 반납")):
                ensure("get_station_imbalance", {"region_id": rid, "top_n": 5, "date_range": date_range})
            if any(word in question for word in ("이용량은 적", "숨은", "저이용", "중요한 대여소")):
                ensure("get_hidden_hubs", {"region_id": rid, "top_n": 5, "date_range": date_range})
            station_ids = re.findall(r"ST-?\d+", question, flags=re.IGNORECASE)
            if station_ids and any(word in question for word in ("숨은", "거점", "검증", "중요")):
                ensure("get_hidden_hub_validation", {"region_id": rid, "station_id": station_ids[0].upper(),
                                                       "date_range": date_range})
            if station_ids and any(word in question for word in ("역할", "기간", "변화", "중요도")):
                ensure("get_station_role_history", {"region_id": rid, "station_id": station_ids[0].upper(), "date_range": date_range})
            if any(word in question for word in ("운영", "이용량", "패턴")):
                ensure("get_region_overview", {"region_id": rid, "date_range": date_range})
            if any(word in question for word in ("우선 검토", "숨은 역할", "후보 유형")):
                ensure("get_role_candidates", {"region_id": rid, "date_range": date_range})
            if rid == "sejong" and not any(e["tool"]=="get_project_conclusion" and e["result"].get("available") and e["result"].get("scope")=="individual_full" for e in evidence):
                ensure("get_data_availability", {"region_id": rid})
            if "이용량" in question and "중심성" in question and rid in ("seoul", "daejeon"):
                ranking = next((e["result"] for e in evidence if e["tool"] == "get_centrality_ranking"
                                and e["result"].get("available") and e["arguments"].get("region_id") in (rid, "서울" if rid == "seoul" else "대전")), None)
                if ranking:
                    for item in ranking["rankings"][:3]:
                        ensure("get_station_details", {"region_id": rid, "station_id": item["station_id"],
                                                       "date_range": date_range})
        if evidence and all(e["result"].get("error") or e["result"].get("available") is False for e in evidence):
            result = guidance("data_unavailable", "선택한 도시·기간·대여소에서 요청한 분석 근거를 확인하지 못했습니다. 대상 ID나 분석 종류를 확인하거나 다른 질문을 선택해 주세요.", _report(question, "", evidence), context, evidence)
            return {**result, **audit.summary(), "llm_status":"tool_data_unavailable"}
        facts = _report(question, "", evidence)["key_findings"]
        messages.append({"role":"system","content":"서버에서 도구로 확정한 사실입니다. 최대·최소와 관측일수는 이 값을 우선 인용하세요: "+json.dumps(facts,ensure_ascii=False)})
        messages.append({"role": "system", "content": "이제 도구를 더 호출하지 마세요. 한국어 일반 문장만 작성하고 내부 도구 문법을 출력하지 마세요. 제공된 수치와 ID만 인용하세요. 오류가 난 도구 결과는 분석에 사용하지 마세요."})
        if any(e["tool"] in {"get_transit_vulnerability","get_improvement_ranking"} for e in evidence):
            messages.append({"role":"system","content":"공간 분석 최종 답변은 짧은 한국어 네 문장으로 제한하세요. 첫 문장에 대상 기간·앵커 유형(지하철역/BRT 정류장)과 후보 수, 둘째 문장에 최대 TOP3 대여소 ID와 실제 대여 건수만 인용하세요. 셋째 문장은 공간 버퍼 시나리오와 실제 개선 효과의 차이, 마지막 문장은 인구·보행망 등 추가 검증 한계입니다. 주소·소수 점수·산식은 근거 패널에서 제공하므로 본문에 긴 원시 소수나 전체 도구 값을 나열하지 마세요."})
        if "결론" in question and any(e["tool"]=="get_project_conclusion" for e in evidence):
            messages.append({"role":"system","content":"최종 결론은 제목·표·번호 목록 없이 총500자 이내의 짧은4문장으로 끝내세요. 도시·관측기간, 후보ID와 확인한 핵심 결과, 의미, 한계를 각각 짧게 쓰세요. 현행 시간표 예시는 관측기간과 별도 기준임을 명시하고 설명을 늘리지 마세요."})
        phase = "final_answer"
        if context and context.get("selected_candidates"):
            messages.append({"role":"system","content":"이번 보고서의 핵심 대상은 사용자가 선택한 후보입니다. 첫 문장에 선택 후보 site_id와 신규 입지/기존 대여소 유형, 도시·기간을 명시하세요. get_site_planning의 selected_candidates 및 selected_scenario에 있는 추가 면적·중복 면적을 근거로 이유를 설명하세요. 전체 신규 후보 수와 앵커 밖 기존 대여소 수를 섞거나 선택 후보를 전체 순위로 대체하지 마세요. 선택 대여소는 별도 대상이며 get_station_details로 확인하지 않은 이용 수치를 덧붙이지 마세요. 끝에는 실제 운영 효과가 아닌 공간 시나리오라는 한계를 명시하세요."})
        remaining = 45 - (time.monotonic() - started)
        if remaining <= 0:
            return failure(504, "분석 시간 제한을 초과했습니다.")
        if len(json.dumps({"messages":messages,"tools":TOOLS},ensure_ascii=False).encode())>100000:
            return failure(413,"분석 근거가 AI 입력 예산을 초과해 서버의 검증된 결과로 요약합니다.")
        completion = audit.complete(client, "final_answer", messages=messages, tools=TOOLS,
                                    tool_choice="none", max_tokens=600, timeout=min(20.0, remaining))
        if completion.usage:
            for key in usage: usage[key] += getattr(completion.usage, key, 0) or 0
        answer = completion.choices[0].message.content or ""
        if "<|tool_call" in answer or "<|tool_arg" in answer or not answer.strip():
            report = _report(question, "", evidence)
            if report["charts"]:
                answer = "검증된 분석 결과: " + "; ".join(str(p.get("station_id", p.get("date", ""))) + " " + str(p.get("value", p.get("rental_count", ""))) for p in report["charts"][0]["points"][:5])
            elif report["key_findings"]:
                answer = "확인된 자료: " + "; ".join(x["label"] + " " + str(x["value"]) + x["unit"] for x in report["key_findings"][:4])
            else:
                answer = "요청한 분석을 뒷받침할 자료가 부족하거나 Solar의 답변 형식을 확인할 수 없습니다."
            if report["limitations"]: answer += " 한계: " + report["limitations"][0]
        return {**finalize_answer(question, answer, evidence, context, getattr(completion.choices[0], "finish_reason", None)),
                "evidence":evidence, **audit.summary(), "model":completion.model, "llm_status":"completed"}
    except AuthenticationError as exc:
        return failure(502, "Solar 인증 오류: API 키를 확인하세요.")
    except RateLimitError as exc:
        return failure(429, "Solar 요청 한도에 도달했습니다. 잠시 후 다시 시도하세요.")
    except APITimeoutError as exc:
        return failure(504, "Solar 응답 시간이 초과되었습니다.")
    except APIConnectionError as exc:
        return failure(502, "Solar 서버 연결에 실패했습니다.")
    except APIStatusError as exc:
        return failure(502, f"Solar API 오류 (HTTP {exc.status_code})")

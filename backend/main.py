from datetime import date
import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from backend.agents.solar import chat
from backend.models.schemas import ChatRequest
from backend.services import data as demo_data
from backend.services import imports, real_data, transit, transit_demand

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

app = FastAPI(title="Bike Link Analysis API", version="0.2.0")
app.add_middleware(CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["GET", "POST"], allow_headers=["*"])


def check_region(region_id):
    if region_id not in {r["region_id"] for r in real_data.REGIONS}:
        raise HTTPException(404, "지역을 찾을 수 없습니다.")


def period(start: date | None, end: date | None):
    if start and end and start > end:
        raise HTTPException(400, "시작일이 종료일보다 늦습니다.")
    return start.isoformat() if start else None, end.isoformat() if end else None


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/regions")
def regions():
    return {"regions": [
        {**region, "availability": real_data.source_meta(region["region_id"])["verification_status"],
         "has_usage": real_data.has_observations("station_usage", region["region_id"]),
         "has_od": real_data.has_observations("od_daily", region["region_id"])}
        for region in real_data.REGIONS]}


@app.get("/api/regions/{region_id}/overview")
def overview(region_id: str, date_start: date | None = None, date_end: date | None = None):
    check_region(region_id)
    return real_data.overview(region_id, *period(date_start, date_end))


@app.get("/api/regions/{region_id}/stations")
def stations(region_id: str, date_start: date | None = None, date_end: date | None = None,
             q: str | None = None, limit: int = 10000):
    check_region(region_id)
    items = real_data.region_stations(region_id, *period(date_start, date_end))
    if q:
        items = [s for s in items if q.lower() in (s["station_id"] + " " + (s["station_name"] or "")).lower()]
    return {**real_data.source_meta(region_id), "stations": items[:max(1, min(limit, 10000))],
            "total": len(items), "available": bool(items),
            "period_start": (real_data.observed_dates(region_id, *period(date_start, date_end)) or [None])[0],
            "period_end": (real_data.observed_dates(region_id, *period(date_start, date_end)) or [None])[-1],
            "message": None if items else "대여소 데이터 미확보"}


@app.get("/api/regions/{region_id}/stations/{station_id}")
def station(region_id: str, station_id: str, date_start: date | None = None, date_end: date | None = None,
            include_cluster: bool = True):
    check_region(region_id)
    start, end = period(date_start, date_end)
    item = next((s for s in real_data.region_stations(region_id, start, end) if s["station_id"] == station_id), None)
    if item is None:
        raise HTTPException(404, "대여소를 찾을 수 없습니다.")
    cluster = (next((c for c in real_data.clusters(region_id, start, end)["clusters"]
                     if c["station_id"] == station_id), None) if include_cluster else None)
    transit_item=next((s for s in transit.linkage(region_id,start,end)["stations"] if s["station_id"]==station_id),None)
    return {**real_data.source_meta(region_id), "station": item, "cluster": cluster, "transit":transit_item}


@app.get("/api/regions/{region_id}/stations/{station_id}/role-history")
def station_role_history(region_id: str, station_id: str, date_end: date | None = None, date_start: date | None = None):
    check_region(region_id)
    if not any(s["station_id"] == station_id for s in real_data.snapshot()["stations"]
               if s["region_id"] == region_id):
        raise HTTPException(404, "대여소를 찾을 수 없습니다.")
    return real_data.station_role_history(region_id, station_id, date_end.isoformat() if date_end else None, date_start.isoformat() if date_start else None)


@app.get("/api/regions/{region_id}/stations/{station_id}/hidden-hub-validation")
def station_hidden_hub_validation(region_id: str, station_id: str, date_end: date | None = None, date_start: date | None = None):
    check_region(region_id)
    result = real_data.hidden_hub_validation(region_id, station_id, date_end.isoformat() if date_end else None, date_start.isoformat() if date_start else None)
    if not result.get("available") and not any(s["station_id"] == station_id for s in real_data.snapshot()["stations"]
                                                if s["region_id"] == region_id):
        raise HTTPException(404, "대여소를 찾을 수 없습니다.")
    return result


@app.get("/api/regions/{region_id}/clusters")
def clusters(region_id: str, date_start: date | None = None, date_end: date | None = None):
    check_region(region_id)
    return real_data.clusters(region_id, *period(date_start, date_end))


@app.get("/api/regions/{region_id}/cluster-stability")
def cluster_stability(region_id: str, date_end: date | None = None, date_start: date | None = None):
    check_region(region_id)
    return real_data.cluster_stability(region_id, date_end.isoformat() if date_end else None, date_start.isoformat() if date_start else None)


@app.get("/api/regions/{region_id}/imbalance")
def imbalance(region_id: str, date_start: date | None = None, date_end: date | None = None,
              limit: int = 100):
    check_region(region_id)
    if not 1 <= limit <= 10000:
        raise HTTPException(400, "limit은 1~10000이어야 합니다.")
    result = real_data.imbalance_result(region_id, *period(date_start, date_end))
    return {**result, "stations": result["stations"][:limit], "total": len(result["stations"])}


@app.get("/api/regions/{region_id}/network")
def network(region_id: str, date_start: date | None = None, date_end: date | None = None,
            node_limit: int = 40):
    check_region(region_id)
    if node_limit not in (30, 40, 50):
        raise HTTPException(400, "node_limit은 30, 40, 50 중 하나여야 합니다.")
    return real_data.network(region_id, *period(date_start, date_end), node_limit)


@app.get("/api/regions/{region_id}/centrality")
def centrality(region_id: str, date_start: date | None = None, date_end: date | None = None):
    check_region(region_id)
    return real_data.centrality_result(region_id, *period(date_start, date_end))


@app.get("/api/regions/{region_id}/hidden-hubs")
def hidden_hubs(region_id: str, date_start: date | None = None, date_end: date | None = None):
    check_region(region_id)
    return real_data.hidden_hubs(region_id, *period(date_start, date_end))


@app.get("/api/regions/{region_id}/role-candidates")
def role_candidates(region_id: str, date_start: date | None = None, date_end: date | None = None):
    check_region(region_id)
    return real_data.role_candidates(region_id, *period(date_start, date_end))


@app.get("/api/regions/{region_id}/similarity")
def similarity(region_id: str, station_id: str, date_start: date | None = None, date_end: date | None = None):
    check_region(region_id)
    try:
        return real_data.similarity_result(region_id, station_id, *period(date_start, date_end))
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.get("/api/compare")
def compare(region_ids: str | None = None, date_start: date | None = None, date_end: date | None = None,
            align_common: bool = False):
    ids = list(dict.fromkeys(x.strip() for x in region_ids.split(","))) if region_ids else None
    if ids is not None:
        if not 1 <= len(ids) <= 4:
            raise HTTPException(400, "1~4개 지역을 선택하세요.")
        for rid in ids:
            check_region(rid)
    return real_data.compare(ids, *period(date_start, date_end), align_common=align_common)


@app.get("/api/data-sources")
def data_sources(region_id: str | None = None):
    if region_id:
        check_region(region_id)
    active = {r["region_id"] for r in real_data.REGIONS}
    return {"data_sources": [s for s in real_data.snapshot()["sources"]
                             if s["region_id"] in active and (region_id is None or s["region_id"] == region_id)]}


@app.get("/api/data-quality")
def data_quality(region_id: str | None = None):
    if region_id:
        check_region(region_id)
    quality = real_data.snapshot()["quality"]
    active = {r["region_id"] for r in real_data.REGIONS}
    return {"quality": quality.get(region_id, {}) if region_id else
            {key: value for key, value in quality.items() if key in active}}


@app.get("/api/data-validation")
def data_validation():
    return real_data.read_json("research/common_period_checks.json", {"message": "공통 2025-12 검증 결과 준비 중"})


@app.get("/api/regions/{region_id}/monthly-trends")
def monthly_trends(region_id: str, year: int | None = None):
    if region_id != "all": check_region(region_id)
    from backend.presentation.monthly_trends import read
    return read(region_id, year)


@app.get("/api/regions/{region_id}/transit-demand")
def transit_demand_comparison(region_id: str, date_start: date | None = None, date_end: date | None = None):
    check_region(region_id)
    return transit_demand.read(region_id, *period(date_start, date_end))


@app.post("/api/regions/{region_id}/upload")
async def upload(region_id: str, kind: str = Form(...), dataset_name: str = Form(...), file: UploadFile = File(...)):
    check_region(region_id)
    return await imports.import_csv(region_id, kind, file, dataset_name)


@app.get("/api/agent/status")
def agent_status():
    return {"configured": bool(os.getenv("UPSTAGE_API_KEY")), "provider": "Upstage Solar"}


@app.post("/api/agent/chat")
def agent_chat(body: ChatRequest):
    return chat(body.message, context=body.context)


# The old synthetic fixture is reachable only through explicit Demo Mode routes.
@app.get("/api/demo/regions")
def demo_regions():
    return {"metadata": demo_data.metadata(), "regions": demo_data.regions()}


@app.get("/api/demo/overview")
def demo_overview(region_id: str = "seoul"):
    if region_id not in {r["region_id"] for r in demo_data.regions()}:
        raise HTTPException(404, "데모 지역을 찾을 수 없습니다.")
    return demo_data.overview(region_id)


@app.get("/api/transit-linkage")
def transit_linkage(city: str = "seoul", date_start: date | None = None, date_end: date | None = None):
    check_region(city)
    start, end = period(date_start, date_end)
    from backend.services import periods,precomputed
    try: start,end=periods.resolve(city,start,end)
    except ValueError as error: raise HTTPException(422,str(error))
    return precomputed.read("transit_linkage",city,start,end)


@app.get("/api/vulnerability")
def vulnerability(city: str = "seoul", date_start: date | None = None, date_end: date | None = None):
    from backend.services.vulnerability import prepared
    check_region(city)
    return prepared(city, *period(date_start,date_end))

@app.get("/api/improvement-ranking")
def improvement_ranking(city: str = "seoul", date_start: date | None = None, date_end: date | None = None, top_n: int = 10):
    from backend.services.vulnerability import prepared
    check_region(city)
    if not 1 <= top_n <= 20:
        raise HTTPException(422,"top_n은 1~20이어야 합니다.")
    return prepared(city, *period(date_start,date_end), top_n=top_n)


@app.get("/api/precomputed/{city}/{action}")
def precomputed_kpi(city: str, action: str, date_start: date | None = None, date_end: date | None = None):
    from backend.services import periods, precomputed
    try: start,end=periods.resolve(city,*period(date_start,date_end))
    except ValueError as error: raise HTTPException(422,str(error))
    return precomputed.read(action,city,start,end)


@app.get("/api/readiness")
def readiness():
    from backend.services.deployment import readiness as status
    from fastapi.responses import JSONResponse
    result=status()
    return JSONResponse(result,status_code=200 if result["ready"] else 503)

@app.get("/api/planning")
def planning(city:str="seoul",date_start:date|None=None,date_end:date|None=None):
    from backend.services.planning import prepared
    check_region(city)
    try:return prepared(city,*period(date_start,date_end))
    except ValueError as error:raise HTTPException(422,str(error))

@app.get("/api/planning/scenario")
def planning_scenario(city:str="seoul",selected:str="",date_start:date|None=None,date_end:date|None=None):
    from backend.services.planning import scenario
    check_region(city)
    try:return scenario(city,*period(date_start,date_end),[s for s in selected.split(",") if s])
    except ValueError as error:raise HTTPException(422,str(error))


@app.get("/api/presentation-context")
def presentation_context(city: str="seoul",date_start:date|None=None,date_end:date|None=None):
    from backend.services import periods
    from backend.presentation.anchors import context
    try: start,end=periods.resolve(city,*period(date_start,date_end))
    except ValueError as error: raise HTTPException(422,str(error))
    return context(city,start,end)


@app.get("/api/decision-evidence")
def decision_evidence(city: str = "seoul", date_start: date | None = None, date_end: date | None = None):
    from backend.services.decision_evidence import read
    return read(city, *period(date_start,date_end))

@app.get("/api/individual/scopes")
def individual_scopes():
    from backend.presentation.individual import scopes
    return scopes()

@app.get("/api/individual/{city}/{action}")
def individual_read(city: str, action: str, date_start: str | None=None, date_end: str | None=None,
                    station_id: str="", q: str="", limit: int=10000):
    from backend.presentation.individual import read
    return read(city,action,{"date_start":date_start,"date_end":date_end,"station_id":station_id,"q":q,"limit":limit})

@app.post("/api/individual/{city}/chat")
def individual_chat(city: str, body: ChatRequest):
    from backend.presentation.individual import scope,context
    s=scope(city)
    supplied=body.context or {}
    start=supplied.get("date_start",s["start"]);end=supplied.get("date_end",s["end"])
    ids=supplied.get("region_ids",[city])
    if ids!=[city]:raise HTTPException(422,"개별 분석은 선택한 한 도시만 허용합니다.")
    selection={"station":supplied.get("selected_station"),"candidate_city":city,
               "candidate_ids":[r.get("site_id") for r in supplied.get("selected_candidates",[])]}
    return chat(body.message,context=context(city,start,end,selection))


@app.get("/api/method-validation")
def method_validation(city: str = "all", scope: str = "common"):
    """Read a separately labelled December experiment; never compute on requests."""
    from backend.research.runtime import presentation
    if scope=="individual":return presentation().individual_report(city)
    if scope!="common":raise HTTPException(422,"지원하지 않는 분석 범위입니다.")
    return presentation().read_support(city)


@app.get("/api/validation-anchor")
def validation_anchor(city: str, anchor_name: str):
    from backend.research.runtime import presentation
    if city not in {"seoul","daejeon","sejong"}:
        raise HTTPException(404,"도시별 점검 역을 선택하세요.")
    return presentation().anchor(city,anchor_name)


@app.get("/api/advanced-research")
def advanced_research(city: str="all", scope: str|None=None, date_start: str|None=None, date_end: str|None=None):
    from backend.research.advanced_runtime import presentation
    return presentation().read(city,scope,date_start,date_end)


@app.get("/api/conclusion")
def project_conclusion(city: str="all", scope: str|None=None):
    from backend.research.conclusion_runtime import presentation
    return presentation().read(city,scope)


@app.get("/api/candidate-notes")
def candidate_notes(city: str, date_start: str, date_end: str):
    import importlib
    from backend.presentation import candidate_notes as notes
    return importlib.reload(notes).read(city,date_start,date_end)


@app.get("/api/planning-upgrades")
def planning_upgrades(city: str = "all", scope: str = "common"):
    import importlib
    from backend.presentation import planning_upgrade_view
    from pathlib import Path
    stamp=Path(planning_upgrade_view.__file__).stat().st_mtime_ns
    if getattr(planning_upgrade_view,"_source_stamp",None)!=stamp:
        importlib.reload(planning_upgrade_view);planning_upgrade_view._source_stamp=stamp
    return planning_upgrade_view.read(city,scope)


@app.get("/api/station-capacity")
def station_capacity(city: str, date_start: str, date_end: str, station_id: str|None=None):
    import importlib
    from backend.presentation import station_capacity as capacity
    stamp=Path(capacity.__file__).stat().st_mtime_ns
    if getattr(capacity,"_source_stamp",None)!=stamp:
        importlib.reload(capacity);capacity._source_stamp=stamp
    return capacity.read(city,date_start,date_end,station_id)


@app.get("/api/connection-review")
def connection_review(city: str="all",date_start: str|None=None,date_end: str|None=None):
    import importlib
    from backend.presentation import connection_review as review
    stamp=Path(review.__file__).stat().st_mtime_ns
    if getattr(review,"_source_stamp",None)!=stamp:
        importlib.reload(review);review._source_stamp=stamp
    return review.read(city,date_start,date_end)

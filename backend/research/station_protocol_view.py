"""Read-only summary of frozen 100-target single-station evaluations."""
import copy,json
from functools import lru_cache
from backend.research import method_validation as m

OUT=m.ROOT/"docs/station-protocol-20261124-v1"
@lru_cache(maxsize=3)
def _load(signature):
    audit=json.loads((OUT/"audit.json").read_text())
    if not audit.get("passed"):raise ValueError("Audit not completed")
    for name,digest in audit["artifacts"].items():
        if m.sha(OUT/name)!=digest:raise ValueError("Report changed")
    independent=json.loads((OUT/"independent-audit.json").read_text())
    if not independent.get("passed") or m.sha(m.ROOT/"scripts/validate/audit_station_protocol.py")!=independent["audit_code_sha256"]:
        raise ValueError("Independent audit changed")
    for name,digest in independent["artifacts"].items():
        if m.sha(OUT/name)!=digest:raise ValueError("Case evidence changed")
    inputs=json.loads((OUT/"inputs.json").read_text())
    for rel,value in inputs.items():
        path=m.ROOT/rel;st=path.stat()
        if (st.st_size,st.st_mtime_ns)!=(value["size"],value["mtime_ns"]):raise ValueError("Source changed")
        if path.suffix!=".sqlite" and m.sha(path)!=value["sha256"]:raise ValueError("Source digest changed")
    return json.loads((OUT/"summary.json").read_text())

def read(city="all",scope="common"):
    if city not in (*m.CITIES,"all") or scope not in ("common","individual") or city=="all" and scope=="individual":
        return {"available":False,"message":"도시·분석 범위를 확인하세요."}
    try:
        inputs=json.loads((OUT/"inputs.json").read_text())
        paths=[OUT/name for name in ("protocol.json","inputs.json","summary.json","audit.json","independent-audit.json")]
        independent=json.loads((OUT/"independent-audit.json").read_text())
        paths += [OUT/name for name in independent["artifacts"]]
        paths += [m.ROOT/"scripts/validate/audit_station_protocol.py"]
        paths += [m.ROOT/rel for rel in inputs]
        signature=tuple((str(p),p.stat().st_size,p.stat().st_mtime_ns) for p in paths)
        report=_load(signature)
        cities=[copy.deepcopy(report["cities"][c+"-"+scope]) for c in (m.CITIES if city=="all" else (city,))]
        diagnostic=read_bottleneck(city)
        for c in cities:
            if diagnostic.get("available"):
                c["diagnostics"]=copy.deepcopy(diagnostic["metrics"].get(c["city"]+"-"+scope))
            # Keep one explicit note instead of repeated long strings in the response.
            c.pop("limitations",None)
            c["conditional_score_note"]="대여소가 속한500m격자의 후보허용조건 적용 전 점수입니다. 위치를 후보에 추가하지 않았으며, 상관이 설치가치나 미래수요를 증명하지 않습니다."
        return {"available":True,"bottleneck":diagnostic,"scope":scope,"period_start":cities[0]["period_start"],"period_end":cities[0]["period_end"],
                "built_at":report["built_at"],"cities":cities,"operational_update":False,
                "sampling_note":"이용량3구간×공간4구역으로 미리 추출. 이전 가림 실험 대상 제외. 단일 가림끼리 입력이 겹치므로 독립적인 새 데이터 성능이 아닙니다.",
                "random_note":"같은 후보풀에서 중복 없이10개를 무작위 선택할 때의 정확한 기대 복구수.",
                "interval_note":"2km 공간블록 재표집1000회의 조건부 변동범위이며 일반화 신뢰도·인과효과를 보증하지 않습니다.",
                "distance_note":"현재 참조 대여소의 관측 거리분포입니다. 과거 설치 의사결정 규칙으로 확정하지 않습니다."}
    except (OSError,ValueError,KeyError,TypeError):
        return {"available":False,"scope":scope,"message":"100곳 점검 자료가 미준비이거나 입력이 변경돼 재검증이 필요합니다. 다른 기간 수치로 대체하지 않습니다."}

BOTTLE=m.ROOT/"docs/station-bottleneck-20261125-v1"
@lru_cache(maxsize=3)
def _bottleneck(signature):
    audit=json.loads((BOTTLE/"audit.json").read_text())
    if not audit.get("passed"):raise ValueError("Diagnostic audit incomplete")
    for name,digest in audit["artifacts"].items():
        if m.sha(BOTTLE/name)!=digest:raise ValueError("Diagnostic output changed")
    protocol=json.loads((BOTTLE/"protocol.json").read_text())
    for name,digest in protocol["inputs"].items():
        if m.sha(m.ROOT/name)!=digest:raise ValueError("Diagnostic source changed")
    return json.loads((BOTTLE/"summary.json").read_text())
def read_bottleneck(city):
    try:
        protocol=json.loads((BOTTLE/"protocol.json").read_text())
        base_key="docs/station-protocol-20261124-v1/summary.json"
        if m.sha(OUT/"summary.json")!=protocol["inputs"][base_key]:raise ValueError("Different baseline report")
        paths=[BOTTLE/"audit.json"]+list(BOTTLE.glob("*.json"))+[m.ROOT/name for name in protocol["inputs"]]
        signature=tuple((str(p),p.stat().st_size,p.stat().st_mtime_ns) for p in paths)
        report=copy.deepcopy(_bottleneck(signature))
        report["cities"]=[report["cities"][c] for c in (m.CITIES if city=="all" else (city,))]
        report["available"]=True
        return report
    except (OSError,ValueError,KeyError,TypeError):
        return {"available":False,"message":"병목 진단 자료가 없거나 입력이 변경되었습니다."}

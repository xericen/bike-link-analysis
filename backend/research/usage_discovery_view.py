"""Immutable offline findings. No SQLite or model calls during requests."""
import copy,json
from functools import lru_cache
from backend.research import method_validation as m
OUT=m.ROOT/"docs/usage-discovery-20261125-v1"

@lru_cache(maxsize=2)
def _load(signature):
    audit=json.loads((OUT/"audit.json").read_text())
    independent=json.loads((OUT/"independent-audit.json").read_text())
    if not audit.get("passed") or not independent.get("passed"):raise ValueError("Audit incomplete")
    for name,digest in audit["artifacts"].items():
        if m.sha(OUT/name)!=digest:raise ValueError("Result changed")
    for name,digest in independent["artifacts"].items():
        if m.sha(OUT/name)!=digest:raise ValueError("Evidence changed")
    if m.sha(m.ROOT/"scripts/validate/audit_usage_discovery.py")!=independent["audit_code_sha256"]:raise ValueError("Audit code changed")
    inputs=json.loads((OUT/"inputs.json").read_text())
    for rel,value in inputs.items():
        path=m.ROOT/rel;st=path.stat()
        if(st.st_size,st.st_mtime_ns)!=(value["size"],value["mtime_ns"]):raise ValueError("Input changed")
        if path.suffix!=".sqlite" and m.sha(path)!=value["sha256"]:raise ValueError("Input digest changed")
    return json.loads((OUT/"summary.json").read_text())

def read(city="all",scope="common"):
    if city not in (*m.CITIES,"all") or scope not in ("common","individual") or (city=="all" and scope=="individual"):
        return {"available":False,"message":"도시·기간 범위를 확인하세요."}
    try:
        inputs=json.loads((OUT/"inputs.json").read_text())
        paths=[*OUT.glob("*.json"),m.ROOT/"scripts/validate/audit_usage_discovery.py",*[m.ROOT/rel for rel in inputs]]
        signature=tuple((str(p),p.stat().st_size,p.stat().st_mtime_ns) for p in paths)
        raw=_load(signature)
        rows=[copy.deepcopy(raw["cities"][c+"-"+scope]) for c in (m.CITIES if city=="all" else (city,))]
        from backend.presentation.candidate_notes import highlight
        for row in rows:
            row["highlight"]=highlight(row["imbalance"]["groups"])
            for group in row["imbalance"]["groups"]:
                for station in group["top"]:station.pop("monthly",None)
        return {"available":True,"scope":scope,"period_start":rows[0]["period_start"],"period_end":rows[0]["period_end"],
                "cities":rows,"built_at":raw["built_at"],"operational_update":False,
                "rule_note":"07~10시·17~20시, 관측7일 이상·시간대 대여+반납30건 이상·전체 관측일75% 이상 같은 방향. 탐색 기준이며 최적 임계값이 아닙니다.",
                "zero_day_note":"이용이 없거나 대여·반납이 같은 날도 전체 관측일 분모에 포함합니다. 관측 누락일은 0으로 채우지 않습니다.",
                "pair_note":"쌍의 대여량은 두 대여소 대여량의 합이며 둘 사이 이동량이 아닙니다. 한 대여소가 여러 쌍에 포함됩니다. 거리별 차이는 주변 밀도·입지 등이 섞인 관측이며 흡수·보완의 인과효과가 아닙니다.",
                "limitation":"현재 위치 자료를 이용한 탐색입니다. 실제 재고 부족·재배치 필요 수량·설치 효과는 확인하지 않았습니다.",
                "variant_note":"기존 p25 간격 변형과 역 인접125m 변형, 총2개를 등록했습니다. 미사용 기간이 없어 성능평가는 실행하지 않았으며 기존 hold-out 1회 규칙을 유지합니다."}
    except (OSError,ValueError,KeyError,TypeError):
        return {"available":False,"message":"추가 발견 자료가 미준비이거나 입력이 변경되었습니다. 다른 기간 결과로 대체하지 않습니다."}

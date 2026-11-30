"""Read-only evidence checks. Passing files is not proof of a visit, permit or causality."""
import hashlib
from datetime import date
from pathlib import Path

REQUIRED = {
    "journeys": ("effective_start", "effective_end", "weekday_definition", "intermediate_times", "source_url"),
    "field": ("visit_at", "observer", "path_passable", "site_permission"),
    "inventory": ("period_start", "period_end", "station_id", "capacity", "inventory_log"),
    "effects": ("installed_at", "comparison_region", "before_start", "before_end", "after_start", "after_end", "confounders"),
}
def validate_record(record, root, start="2025-12-01", end="2025-12-31", candidates=None):
    errors=[]
    kind=record.get("kind")
    if kind not in REQUIRED:
        return {"file_checks_passed": False, "errors": ["지원하지 않는 증빙 종류"], "verified": False}
    if record.get("city") not in {"seoul","daejeon","sejong"}:
        errors.append("지원 도시의 명확한 연결 필요")
    if kind in {"field","effects"} and not record.get("site_id"):
        errors.append("후보 ID 연결 필요")
    if candidates is not None and kind in {"field","effects"} and (record.get("city"),record.get("site_id")) not in candidates:
        errors.append("기존 점검 대상의 도시·후보 ID와 연결되지 않음")
    for key in REQUIRED[kind]:
        if record.get(key) is None or record.get(key) == "":
            errors.append("필수 항목 누락: "+key)
    def parsed(key):
        try:
            return date.fromisoformat(str(record[key])[:10])
        except (ValueError, KeyError, TypeError):
            errors.append("유효한 날짜 필요: "+key)
            return None
    if kind=="journeys":
        a,b=parsed("effective_start"),parsed("effective_end")
        if a and b and not (a<=date.fromisoformat(start)<=date.fromisoformat(end)<=b):
            errors.append("시간표 시행 기간이 선택 분석기간 전체를 포함하지 않음")
        if record.get("intermediate_times") is not True:
            errors.append("중간 정류장 시각 미확인")
    elif kind=="field":
        parsed("visit_at")
        for key in ("path_passable","site_permission"):
            if record.get(key) is not True:
                errors.append("현장 확인 필요: "+key)
    elif kind=="inventory":
        a,b=parsed("period_start"),parsed("period_end")
        if a and b and not (a<=date.fromisoformat(start)<=date.fromisoformat(end)<=b):
            errors.append("재고 기록이 선택 분석기간 전체를 포함하지 않음")
        capacity=record.get("capacity")
        if isinstance(capacity,bool) or not isinstance(capacity,(int,float)) or capacity<0:
            errors.append("유효한 거치 용량 필요")
    elif kind=="effects":
        installed=parsed("installed_at")
        a,b,c,d=(parsed(k) for k in ("before_start","before_end","after_start","after_end"))
        if all(v is not None for v in (installed,a,b,c,d)) and not (a<=b<installed<=c<=d):
            errors.append("설치 전후 기간의 순서 또는 중복 오류")
    files=record.get("attachments",[])
    if not files:errors.append("증빙 파일과 SHA-256 필요")
    for item in files:
        if not isinstance(item,dict):
            errors.append("올바른 첨부 파일 명세 필요")
            continue
        name=item.get("path","")
        path=(Path(root)/name).resolve()
        if not name or not path.is_relative_to(Path(root).resolve()) or not path.is_file():
            errors.append("증빙 폴더 내부의 실제 파일 필요")
            continue
        digest=hashlib.file_digest(path.open("rb"),"sha256").hexdigest()
        if digest!=item.get("sha256"):
            errors.append("증빙 파일 SHA-256 불일치")
    return {"file_checks_passed":not errors,"errors":errors,"verified":False,
            "interpretation":"파일·기간·필수값 검사입니다. 자료 진위·현장 허가·재고 연속성·인과 효과는 담당자 확인 전까지 미검증입니다."}

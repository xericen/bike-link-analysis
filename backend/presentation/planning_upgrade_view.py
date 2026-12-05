"""Read verified versioned outputs only; dirty inputs never fall back to an older version."""
from backend.presentation.json_evidence import object_json
import copy,json,re
from functools import lru_cache
from pathlib import Path
from backend.research import method_validation as m
BASE=m.ROOT/"data/derived/planning-upgrades"
def digest(p):return m.sha(p)
@lru_cache(maxsize=2)
def _load(signature,version):
 folder=BASE/version;audit=object_json((folder/"audit.json").read_text())
 if not audit.get("passed") or audit.get("version")!=version:raise ValueError("Audit missing")
 for name,h in audit["artifacts"].items():
  if Path(name).name!=name or digest(folder/name)!=h:raise ValueError("Artifact changed")
 manifest=object_json((folder/"inputs.json").read_text())
 for rel,value in manifest.items():
  path=m.ROOT/rel;st=path.stat()
  if(st.st_size,st.st_mtime_ns)!=(value["size"],value["mtime_ns"]):raise ValueError("Input changed")
  if path.suffix!=".sqlite" and digest(path)!=value["sha256"]:raise ValueError("Source changed")
 return object_json((folder/"summary.json").read_text())
def read(city="all",scope="common"):
 if city not in ("all",*m.CITIES) or scope not in ("common","individual") or city=="all" and scope=="individual":
  return {"available":False,"status":"invalid_scope","message":"도시·분석 범위를 확인하세요."}
 try:
  active=object_json((BASE/"active.json").read_text());version=active["version"]
  if not re.fullmatch(r"[0-9a-f]{64}",version):raise ValueError("Invalid version")
  folder=BASE/version;inputs=object_json((folder/"inputs.json").read_text())
  paths=list(folder.glob("*.json"))+[BASE/"active.json"]+[m.ROOT/r for r in inputs]
  signature=tuple((str(p),p.stat().st_size,p.stat().st_mtime_ns) for p in paths)
  result=_load(signature,version)
  rows=[copy.deepcopy(result["cities"][c+"-"+scope]) for c in (m.CITIES if city=="all" else (city,))]
  return {"available":True,"status":"ready","version":version,"built_at":result["built_at"],"scope":scope,
          "period_start":rows[0]["period_start"],"period_end":rows[0]["period_end"],"cities":rows,
          "operational_update":False,"version_note":"자료·코드가 바뀌면 갱신 필요로 전환합니다. 화면 요청 중 재계산하지 않습니다."}
 except (OSError,ValueError,KeyError,TypeError):
  return {"available":False,"status":"refresh_required","message":"새 분석의 입력·버전 확인이 필요합니다. 오프라인 갱신을 실행하세요. 이전 결과로 대체하지 않습니다."}

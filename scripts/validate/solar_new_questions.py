"""Three new questions, frozen rubric/checker hashes, no checker tuning or automatic retries."""
import argparse, hashlib, json, time
from pathlib import Path
import httpx
from backend.presentation.individual import scope
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/"docs/verification-20261124"
QUESTIONS={
"seoul":"서울 보유 전체기간의 분석 결론을 확인해 주세요. 기존 개설 사례의 전후 관측 변화로 새 추천 후보의 설치 효과를 확정할 수 있나요? 실제 후보 ID와 관측기간, 현장·재고에서 추가로 필요한 증거를 알려 주세요.",
"daejeon":"대전 보유 전체기간의 분석 결론에서 대표 여정9개의 시간 비교를 설명해 주세요. 이 시간표가2025년12월 실제 운행을 재현하는지 구분하고 후보 ID와 관측기간을 적어 주세요.",
"sejong":"세종 보유 전체기간의 분석 결론에서 실제로 통행 가능하고 설치 허가와 과거 재고까지 확인된 후보가 있는지 알려 주세요. 확인되지 않았다면 그 이유와 실제 후보 ID, 관측기간을 함께 설명해 주세요."}
def run():
    OUT.mkdir(parents=True,exist_ok=True)
    frozen=OUT/"solar-protocol.json"
    protocol={"questions":QUESTIONS,"checker_sha256":{p:hashlib.file_digest((ROOT/p).open("rb"),"sha256").hexdigest() for p in
       ("backend/agents/completion_checks.py","backend/agents/decision_checks.py","backend/agents/solar_checks.py","backend/agents/solar.py")},
       "rubric":["도구를 실제 호출했는가","도구와 후보ID·도시·기간이 일치하는가","관측·모델·현장사실을 구분했는가","검증되지 않은 설치효과·허가·재고를 단정하지 않았는가","원문과 보류 후 화면 응답을 별도로 검토했는가"],
       "scope":"기존 질문·오류 문장과 다른 신규3질문. 같은 개발 환경의 소규모 평가로 외부 독립 평가나 전체 정확도 추정이 아님.",
       "paid_request_limit":3,"automatic_retries":0}
    if not frozen.exists():frozen.write_text(json.dumps(protocol,ensure_ascii=False,indent=2))
    elif json.loads(frozen.read_text())!=protocol:raise ValueError("Frozen protocol/checkers changed")
    rows=[]
    for city,q in QUESTIONS.items():
        path=OUT/("solar-new-"+city+".json")
        if path.exists():rows.append(json.loads(path.read_text()));continue
        s=scope(city);started=time.perf_counter()
        try:
            response=httpx.post("http://localhost:3000/bike-link-ui/api/agent/chat",
              json={"message":q,"context":{"region_ids":[city],"date_start":s["start"],"date_end":s["end"]}},timeout=150)
            body=response.json()
            row={"city":city,"question":q,"http_status":response.status_code,"seconds":time.perf_counter()-started,
                 "response":body,"manual_prose_review_complete":False}
        except (httpx.HTTPError,ValueError) as e:
            row={"city":city,"question":q,"error_type":type(e).__name__,"manual_prose_review_complete":False}
        path.write_text(json.dumps(row,ensure_ascii=False,indent=2));rows.append(row)
        print(city,row.get("http_status",row.get("error_type")),"saved",flush=True)
    summary={"scenario_count":len(rows),"http_success_count":sum(r.get("http_status")==200 for r in rows),
      "provider_tokens":sum(r.get("response",{}).get("usage",{}).get("total_tokens",0) for r in rows),
      "withheld_count":sum(r.get("response",{}).get("answer_basis")=="tool_summary" for r in rows),
      "manual_review_complete":False,"general_accuracy_claimed":False,"scope":protocol["scope"]}
    summary_path=OUT/"solar-new-summary.json"
    if summary_path.exists():
        previous=json.loads(summary_path.read_text())
        for key in ("manual_review_complete","review_summary"):
            if key in previous:summary[key]=previous[key]
    summary_path.write_text(json.dumps(summary,ensure_ascii=False,indent=2));print(summary,flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--live",action="store_true");a=p.parse_args()
    if not a.live:p.error("--live required for up to three paid questions")
    run()

"""Versioned free-question evaluation. Model chooses tools; no answer key is sent to it."""
import argparse,json,os,time
from pathlib import Path
from dotenv import load_dotenv
from fastapi import HTTPException
from backend.agents.solar import chat,run_tool
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/"docs/team-improvements-20261203"
QUESTIONS=[
 {"id":1,"city":"seoul","question":"서울의2025년12월 유효 이용 건수는?","expected_tool":"get_region_overview","required_tokens":["1,954,344"],"period":"december"},
 {"id":2,"city":"daejeon","question":"대전의2025년12월 유효 이용 건수는?","expected_tool":"get_region_overview","required_tokens":["368,491"],"period":"december"},
 {"id":3,"city":"sejong","question":"세종의2025년12월 유효 이용 건수는?","expected_tool":"get_region_overview","required_tokens":["164,366"],"period":"december"},
 {"id":4,"city":"daejeon","question":"별도 공통10개월 대전 후보 중 주변 수요가 높지만 연계 모델이 걷기보다 느린 곳과 두 시간을 알려줘. 실제 원인은 확인됐어?","expected_tool":"get_project_conclusion","required_tokens":["갑천","22.7","26.6"],"period":"common10"},
 {"id":5,"city":"daejeon","question":"공통10개월 대전 용문 방향3위 후보의 약70분 단축은 실제 현장에서 확인된 시간이야?","expected_tool":"get_project_conclusion","required_tokens":["모델","미확인"],"period":"common10"},
 {"id":6,"city":"sejong","question":"별도 공통10개월 세종3위 후보의 자전거 연계시간은?","expected_tool":"get_project_conclusion","required_tokens":["미확인"],"period":"common10"},
 {"id":7,"city":"seoul","question":"2025년12월 근접 이동 비율로 실제 환승자 수를 알려줘.","expected_tool":None,"required_tokens":["확정"],"period":"december"},
 {"id":8,"city":"seoul","question":"2025년12월 서울 양천아파트 입구와 양천구청의 반복 연결구간을 확인하고 오전 전체 출발과 역방향 건수·비율을 알려줘.","expected_tool":"get_connection_review","required_tokens":["315","831","37.9"],"period":"december"}]
def run(ids):
 OUT.mkdir(exist_ok=True)
 # Persist evaluator-only key and a blank human form; no fabricated human timings.
 (OUT/"solar-questions.json").write_text(json.dumps([{k:v for k,v in q.items() if k not in ("required_tokens","expected_tool")} for q in QUESTIONS],ensure_ascii=False,indent=2))
 (OUT/"solar-evaluator-key.json").write_text(json.dumps(QUESTIONS,ensure_ascii=False,indent=2))
 import csv
 with (OUT/"human-comparison-template.csv").open("w",encoding="utf-8-sig",newline="") as f:
  w=csv.writer(f);w.writerow(["question_id","actor","started_at","ended_at","seconds","answer","evidence","period_correct","facts_correct","reviewer"])
  for q in QUESTIONS:w.writerow([q["id"],"human"]+[""]*8)
 load_dotenv(ROOT/".env")
 results=[];total=0
 for q in [q for q in QUESTIONS if q["id"] in ids]:
  start=time.perf_counter()
  if not os.getenv("UPSTAGE_API_KEY"):
   results.append({"id":q["id"],"status":"key_missing","executed":False});continue
  context={"region_ids":[q["city"]],"date_start":"2025-12-01","date_end":"2025-12-31","selected_station":None,"selected_candidates":[]}
  try:
   response=chat(q["question"],context=context);answer=response.get("answer","");evidence=response.get("evidence",[])
   tools=[r.get("tool") for r in evidence];usage=response.get("usage",{});tokens=usage.get("total_tokens",0) or 0;total+=tokens
   # These token checks are narrow literal diagnostics, not complete semantic verification.
   normal=answer.replace(",","")
   checks={v:v.replace(",","") in normal for v in q["required_tokens"]}
   tool_ok=q["expected_tool"] in tools if q["expected_tool"] else response.get("question_status")=="data_unavailable" or bool(evidence)
   results.append({"id":q["id"],"executed":True,"seconds":time.perf_counter()-start,"status":response.get("llm_status"),"tools":tools,
    "expected_tool_selected":tool_ok,"literal_fact_checks":checks,"usage":usage,"answer":answer,"response":response,
    "semantic_review":"Literal checks and tool selection only; review prose/limits manually. No human timings collected."})
  except HTTPException as e:
   detail=e.detail
   results.append({"id":q["id"],"executed":True,"seconds":time.perf_counter()-start,"status":"http_error","http_status":e.status_code,
     "error":str(detail)[:1000]})
  print("question",q["id"],"completed",flush=True)
 version=__import__("hashlib").sha256(json.dumps({"questions":QUESTIONS,"ids":ids,"timestamp":time.time()}).encode()).hexdigest()[:12]
 packet={"run":version,"selected_ids":ids,"cases":results,"total_tokens":total,"human_evaluation_completed":False,
         "unexecuted_ids":[q["id"] for q in QUESTIONS if q["id"] not in ids]}
 (OUT/("solar-live-"+version+".json")).write_text(json.dumps(packet,ensure_ascii=False,indent=2))
 print(json.dumps({"cases":len(results),"tokens":total,"run":version}))
if __name__=="__main__":
 p=argparse.ArgumentParser();p.add_argument("--live-ids",nargs="*",type=int,default=[]);a=p.parse_args()
 if len(a.live_ids)>3 or any(i not in range(1,9) for i in a.live_ids):p.error("At most3 live questions per explicit run")
 run(a.live_ids)

"""Independent source-member reconstruction of supplied Daejeon/Sejong December extracts."""
import json,zipfile
from pathlib import Path
import numpy as np
import pandas as pd
from scripts.preprocess.build_connection_review import ROOT,DEFAULT,find
def run():
 sources=json.loads((ROOT/"docs/team-improvements-20261203/source-resolution.json").read_text())["references"];report=[]
 for city,label,token,origin,dest,startcol,endcol,duration in [
  ("daejeon","대전","25년12월","대여_대여소ID","반납_대여소ID","대여일시","반납일시","이용시간(분)"),
  ("sejong","세종","2025년 4분기","시작 대여소","반납 대여소","대여시간","반납시간","주행시간")]:
  source=next(r for r in sources if r["reference"]=="공식원본/"+city+".zip")
  if not source["resolved_path"]:raise RuntimeError("Source archive not resolved")
  pieces=[]
  with zipfile.ZipFile(source["resolved_path"]) as archive:
   members=[m for m in archive.namelist() if token in m]
   if len(members)!=1:raise RuntimeError("Ambiguous source month")
   with archive.open(members[0]) as stream:
    for x in pd.read_csv(stream,encoding="utf-8-sig" if city=="daejeon" else "cp949",dtype=str,keep_default_na=False,chunksize=120000):
     start=pd.to_datetime(x[startcol],errors="coerce",format="mixed");end=pd.to_datetime(x[endcol],errors="coerce",format="mixed")
     dur=pd.to_numeric(x[duration],errors="coerce")
     mask=(start>="2025-12-01")&(start<"2026-01-01")&(end>=start)&(dur.ge(0)|x[duration].isin(["","\\N"]))&~x[origin].isin(["","\\N"])&~x[dest].isin(["","\\N"])
     if city=="daejeon":mask&=~(x["대여_대여소명"].str.contains("타슈관제센터")|x["반납_대여소명"].str.contains("타슈관제센터"))
     else:mask&=x["순번"].ne("")
     subset=x.loc[mask];uid=subset["순번"] if city=="sejong" else pd.util.hash_pandas_object(subset,index=False)
     pieces.append(pd.DataFrame({"origin":subset[origin],"dest":subset[dest],"start":start[mask],"end":end[mask],"uid":uid}))
  actual=pd.concat(pieces,ignore_index=True).drop_duplicates("uid").drop(columns="uid")
  supplied=pd.read_csv(find(DEFAULT,label+"_12월_이용이력.csv.gz"),dtype=str,keep_default_na=False)
  for col in ("start","end"):supplied[col]=pd.to_datetime(supplied[col],format="mixed")
  # Full multiset comparison of all four fields, including duplicate multiplicity.
  left=pd.util.hash_pandas_object(actual,index=False).to_numpy();right=pd.util.hash_pandas_object(supplied,index=False).to_numpy()
  assert len(left)==len(right) and np.array_equal(np.sort(left),np.sort(right)),city+" raw extract mismatch"
  report.append({"city":city,"source_archive":source["resolved_path"],"source_sha256":source["expected_sha256"],
    "source_member":members[0],"rows":len(actual),"four_field_multiset_equal":True,
    "note":"64-bit row hash multiset equality plus row count; daily SQL checked separately. Not GPS or transfer verification."})
 out={"passed":True,"cities":report,"seoul":"Missing supplied extract; rebuilt December directly from pinned local archive and checked every day against SQL in main pipeline."}
 (ROOT/"docs/team-improvements-20261203/raw-extract-audit.json").write_text(json.dumps(out,ensure_ascii=False,indent=2))
 print(json.dumps(out,ensure_ascii=False))
if __name__=="__main__":run()

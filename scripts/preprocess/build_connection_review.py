"""Read-only source reconstruction -> immutable December OD evidence. No live routing or LLM."""
import argparse,csv,gzip,hashlib,json,os,sqlite3,unicodedata,zipfile
from collections import Counter
from pathlib import Path
import numpy as np
import pandas as pd
from backend.research.connection_review import route_review,score_ranks
ROOT=Path(__file__).resolve().parents[2];DEFAULT=Path("/opt/app/12.03");BASE=ROOT/"data/derived/connection-review"
CITIES={"seoul":"서울","daejeon":"대전","sejong":"세종"}
def sha(p):
 h=hashlib.sha256()
 with Path(p).open("rb") as f:
  for chunk in iter(lambda:f.read(8*1024*1024),b""):h.update(chunk)
 return h.hexdigest()
def find(folder,name):
 values=[p for p in folder.rglob("*") if p.is_file() and unicodedata.normalize("NFC",p.name)==name]
 if len(values)!=1:raise ValueError("Missing/ambiguous "+name)
 return values[0]
def read_csv(folder,name):return pd.read_csv(find(folder,name),encoding="utf-8-sig",keep_default_na=False)
def metres(lat,lon,lat2,lon2):
 a,b=np.radians(lat),np.radians(lat2)
 h=np.sin((b-a)/2)**2+np.cos(a)*np.cos(b)*np.sin(np.radians(lon2-lon)/2)**2
 return 12742017.6*np.arcsin(np.sqrt(np.clip(h,0,1)))
def source_audit(folder):
 rows=[];missing=[]
 source=read_csv(folder,"출처와지문.csv")
 for _,r in source.iterrows():
  rel=r["상대경로"];p=next((p for p in folder.rglob("*") if p.is_file() and p.is_relative_to(find(folder,"먼저_보기.html").parent) and unicodedata.normalize("NFC",str(p.relative_to(find(folder,"먼저_보기.html").parent)))==rel),None)
  if p is None:
   # Resolve archived references only with an exact SHA match, never a guessed replacement.
   local={"common-december-validation-20261118.json":ROOT/"docs/common-december-validation-20261118.json",
    "transit_demand_202512.json":ROOT/"data/reference/transit_demand_202512.json",
    "seoul.zip":ROOT/"data/raw/seoul-trips-2025.zip"}.get(Path(rel).name)
   if local and local.exists() and sha(local)==r["SHA256"]:p=local
  if p is None:missing.append(rel);continue
  actual=sha(p)
  if actual!=r["SHA256"]:raise ValueError("Source fingerprint mismatch: "+rel)
  rows.append({"reference":rel,"resolved_path":str(p),"sha256":actual})
 return {"verified":rows,"unresolved":missing,"note":"Unresolved originals are not claimed reconstructed. December extract and SQL daily totals are checked independently."}
def trips(folder,city):
 if city!="seoul":
  return pd.read_csv(find(folder,CITIES[city]+"_12월_이용이력.csv.gz"),dtype=str,keep_default_na=False)
 archive=ROOT/"data/raw/seoul-trips-2025.zip"
 pieces=[];seen=set()
 with zipfile.ZipFile(archive) as z:
  names=[n for n in z.namelist() if "_2512.csv" in n]
  if len(names)!=1:raise ValueError("December member missing")
  with z.open(names[0]) as stream:
   for x in pd.read_csv(stream,encoding="cp949",dtype=str,keep_default_na=False,chunksize=120000):
    start=pd.to_datetime(x["대여일시"],errors="coerce",format="mixed");end=pd.to_datetime(x["반납일시"],errors="coerce",format="mixed")
    length=pd.to_numeric(x["이용시간(분)"],errors="coerce")
    good=(start>="2025-12-01")&(start<"2026-01-01")&(end>=start)&(length.ge(0)|x["이용시간(분)"].isin(["","\\N"]))&~x["대여대여소ID"].isin(["","\\N"])&~x["반납대여소ID"].isin(["","\\N"])
    t=x.loc[good];hashes=pd.util.hash_pandas_object(t,index=False)
    unique=~hashes.isin(seen)&~hashes.duplicated();seen.update(hashes)
    pieces.append(pd.DataFrame({"origin":t.loc[unique,"대여대여소ID"],"dest":t.loc[unique,"반납대여소ID"],
      "start":start.loc[t.index[unique]],"end":end.loc[t.index[unique]]}))
 return pd.concat(pieces,ignore_index=True)
def analyze_city(folder,city,anchors,repeats):
 label=CITIES[city];s=read_csv(folder,label+"_최근접거점.csv")
 s["대여소ID"]=s["대여소ID"].astype(str)
 a=anchors[anchors["도시"]==city];ac=a[["위도","경도"]].astype(float).to_numpy()
 coord=s[["위도","경도"]].apply(pd.to_numeric,errors="coerce").to_numpy();valid=np.isfinite(coord).all(axis=1)
 distances=np.full(len(s),np.nan);anchor_ix=np.zeros(len(s),dtype=int)
 for i in np.flatnonzero(valid):
  d=metres(coord[i,0],coord[i,1],ac[:,0],ac[:,1]);j=int(d.argmin());anchor_ix[i]=j;distances[i]=d[j]
 near=valid&(distances<=300);far=valid&(distances>500)
 names=np.array([a.iloc[j]["거점명"] for j in anchor_ix]);anchor_ids=np.array([a.iloc[j]["거점ID"] for j in anchor_ix])
 # Match the team's name grouping only when homonyms share a small local area.
 for name in set(names[near]):
  pts=ac[a["거점명"].to_numpy()==name]
  if len(pts)>1 and np.max(metres(pts[0,0],pts[0,1],pts[:,0],pts[:,1]))>1000:raise ValueError("Ambiguous distant anchor name: "+name)
 x=trips(folder,city);dt=pd.to_datetime(x["start"],format="mixed");end=pd.to_datetime(x["end"],format="mixed",errors="coerce")
 if dt.isna().any() or end.isna().any() or (end<dt).any() or not ((dt>="2025-12-01")&(dt<"2026-01-01")).all():raise ValueError("Bad trip dates")
 lookup={v:i for i,v in enumerate(s["대여소ID"])};o=x.origin.map(lookup);d=x.dest.map(lookup)
 if o.isna().any() or d.isna().any():raise ValueError("Unknown trip ID")
 o=o.to_numpy(dtype=int);d=d.to_numpy(dtype=int);day=dt.dt.day.to_numpy();hour=dt.dt.hour.to_numpy()
 daily=dict(sorted(Counter(dt.dt.strftime("%Y-%m-%d")).items()))
 with sqlite3.connect((ROOT/"data/individual"/city/"analysis.sqlite").resolve().as_uri()+"?mode=ro",uri=True) as db:
  expected=dict(db.execute("SELECT date,SUM(trip_count) FROM od_daily WHERE date BETWEEN '2025-12-01' AND '2025-12-31' GROUP BY date"))
 if daily!=expected:raise ValueError("Independent SQL daily mismatch "+city)
 keep=(dt.dt.weekday.to_numpy()<5)&(day!=25);am=keep&(hour>=7)&(hour<10);pm=keep&(hour>=17)&(hour<20)
 into=far[o]&near[d];back=near[o]&far[d];known=valid[o]&valid[d]
 def table(mask,homes,ends):
  return pd.DataFrame({"home":homes[mask],"anchor":names[ends[mask]],"day":day[mask]}).groupby(["home","anchor","day"]).size().rename("n").reset_index()
 aa=table(am&into,o,d);pp=table(pm&back,d,o)
 merged=aa.merge(pp,on=["home","anchor","day"],how="outer",suffixes=("_am","_pm")).fillna(0)
 merged["both"]=(merged.n_am>0)&(merged.n_pm>0)
 grouped=merged.groupby(["home","anchor"]).agg(am=("n_am","sum"),pm=("n_pm","sum"),both=("both","sum")).reset_index()
 grouped["minimum"]=grouped[["am","pm"]].min(axis=1)
 grouped=grouped.sort_values(["both","minimum","am","home","anchor"],ascending=[False,False,False,True,True])
 denominator=np.bincount(o[am],minlength=len(s));links=[]
 for row in grouped.head(20).itertuples():
  home=int(row.home);edges=[];ends=np.flatnonzero(near&(names==row.anchor))
  for other in ends:
   n1=int(np.sum(am&into&(o==home)&(d==other)));n2=int(np.sum(pm&back&(d==home)&(o==other)))
   if n1+n2:edges.append({"station_id":str(s.iloc[other]["대여소ID"]),"station_name":str(s.iloc[other]["명칭"]),"latitude":float(coord[other,0]),"longitude":float(coord[other,1]),"morning":n1,"evening":n2})
  links.append({"station_id":str(s.iloc[home]["대여소ID"]),"station_name":str(s.iloc[home]["명칭"]),"anchor_name":row.anchor,
   "latitude":float(coord[home,0]),"longitude":float(coord[home,1]),"morning":int(row.am),"evening":int(row.pm),"both_days":int(row.both),
   "eligible_days":22,"morning_origin_total":int(denominator[home]),"morning_share":float(row.am/denominator[home]) if denominator[home] else None,
   "edges":edges})
 rep=read_csv(folder,"대표구간.csv")
 attached=rep[rep["도시"]==label].iloc[0];first=links[0]
 assert first["station_id"]==str(attached["동네대여소ID"]) and first["morning"]==int(attached["오전_동네에서역_건"]) and first["evening"]==int(attached["오후_역에서동네_건"]) and first["both_days"]==int(attached["양방향모두관측일"])
 mask=am&known;orig=o[mask];dest=d[mask];hours=hour[mask];lat,lon=coord.T
 bins=np.array([0,500,1000,2000,4000,8000])
 def band(begin,finish):return np.where(begin==finish,-1,np.searchsorted(bins,metres(lat[begin],lon[begin],lat[finish],lon[finish]),side="right")-1)
 bands=band(orig,dest);pools=[np.flatnonzero((hours==h)&(bands==b)) for h in (7,8,9) for b in np.unique(bands)]
 random=[]
 for run in range(repeats):
  shuffled=dest.copy();rng=np.random.default_rng(261202+run);trace=[]
  for sweep in range(12):
   for group in pools:
    if len(group)<2 or bands[group[0]]<0:continue
    order=rng.permutation(group);l=order[:len(group)//2];r=order[len(group)//2:2*(len(group)//2)];b=bands[group[0]]
    ok=(band(orig[l],shuffled[r])==b)&(band(orig[r],shuffled[l])==b);ll,rr=l[ok],r[ok];shuffled[ll],shuffled[rr]=shuffled[rr],shuffled[ll]
   if sweep in (0,3,7,11):trace.append({"sweep":sweep+1,"changed_fraction":float(np.mean(shuffled!=dest)),"share":float(np.mean(far[orig]&near[shuffled]))})
  assert np.array_equal(np.bincount(dest,minlength=len(s)),np.bincount(shuffled,minlength=len(s)))
  assert np.array_equal(bands,band(orig,shuffled))
  random.append({"seed":261202+run,"share":float(np.mean(far[orig]&near[shuffled])),"changed_fraction":float(np.mean(shuffled!=dest)),"sweeps":trace})
 observed=float(np.mean(far[orig]&near[dest]));mean=float(np.mean([v["share"] for v in random]))
 connection=np.bincount(o[am&into],minlength=len(s))+np.bincount(d[pm&back],minlength=len(s))
 planning=json.loads(find(folder,"december_sites.json").read_text())["profiles"][city]["top3"];candidates=[]
 for site in planning:
  around=valid&(metres(site["latitude"],site["longitude"],coord[:,0],coord[:,1])<=1000)
  candidates.append({"site_id":site["site_id"],"rank":site["rank"],"latitude":site["latitude"],"longitude":site["longitude"],"district":site["district"],
    "nearby_rentals_1000m":site["nearby_rentals_1000m"],"connection_demand":int(connection[around].sum()),
    "connected_home_station_count":int(np.sum(around&(connection>0)))})
 flow=pd.concat([pd.DataFrame({"home":s["대여소ID"].to_numpy()[o[am&into]],"near":s["대여소ID"].to_numpy()[d[am&into]]}),
                 pd.DataFrame({"home":s["대여소ID"].to_numpy()[d[pm&back]],"near":s["대여소ID"].to_numpy()[o[pm&back]]})]).groupby(["home","near"]).size()
 flows=[{"home":str(home),"near":str(near_id),"count":int(count)} for (home,near_id),count in flow.items()]
 return {"connection_flows":flows,"city":city,"trips":len(x),"observed_days":len(daily),"unknown_endpoint_trips":int(np.sum(~known)),"daily":daily,"links":links,
  "baseline":{"denominator":len(orig),"observed_share":observed,"random_mean_share":mean,"difference_percentage_points":100*(observed-mean),
    "mean_changed_fraction":float(np.mean([v["changed_fraction"] for v in random])),"replicates":random,
    "warning":"도시·시각·거리 구간과 도착지 주변합을 고정한 탐색 비교. 낮은 교환율·미수렴 가능성에 주의합니다.",
    "marginals_and_distance_preserved":True,"confidence_interval":None},
  "candidates":score_ranks(candidates),"candidate_scope":"기존 상위3곳 내부 비교; 전체 후보 성능 검증 아님"}
def run(folder,repeats):
 files=sorted(p for p in folder.rglob("*") if p.is_file())
 manifest={str(p.relative_to(folder)):{"size":p.stat().st_size,"sha256":sha(p)} for p in files}
 manifest["local_seoul_archive"]={"size":(ROOT/"data/raw/seoul-trips-2025.zip").stat().st_size,"sha256":sha(ROOT/"data/raw/seoul-trips-2025.zip")}
 sources=source_audit(folder)
 anchors=read_csv(folder,"교통거점.csv")
 result={"schema":1,"period_start":"2025-12-01","period_end":"2025-12-31","scope":"common_december_only",
   "source_audit":sources,"inputs":manifest,"cities":[],"route_period_label":"2025년 1월·4~12월 별도 공통10개월",
   "limitations":["OD 양끝 직선은 실제 이동경로·개인 왕복·실제 환승이 아닙니다.","경로는 현재 OSM 모델이며 현장 실측이 아닙니다.",
    "동일12월 자료의 탐색이며 새 미사용기간 독립 평가는 미실행입니다.","공식 자전거도로 선형·현장측정·사람 수행시간은 미확보입니다."]}
 for city in CITIES:
  result["cities"].append(analyze_city(folder,city,anchors,repeats));print(city,"reconstructed and checked",flush=True)
 conclusion=json.loads(find(folder,"conclusion_results.json").read_text())
 result["routes"]=[route_review(s,c["city"],result["route_period_label"]) for c in conclusion["common_cities"] for s in c["candidates"]]
 result["protocol"]={"holiday_excluded":["2025-12-25"],"hours":{"morning":[7,10],"evening":[17,20]},"far_m":500,"near_m":300,
  "random_repeats":repeats,"sweeps":12,"match_precision":"float64 before rounding","score_update":False,
  "new_holdout_run":False,"field_measurement_run":False,"paid_solar_run":False}
 version=hashlib.sha256(json.dumps({"inputs":manifest,"script":sha(Path(__file__)),"logic":sha(ROOT/"backend/research/connection_review.py"),"repeats":repeats},sort_keys=True).encode()).hexdigest()
 result["version"]=version;target=BASE/version
 if target.exists():raise RuntimeError("Existing immutable version retained")
 target.mkdir(parents=True);f=target/"results.json";f.write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))
 pointer={"version":version,"sha256":sha(f)};tmp=BASE/"active.tmp";tmp.write_text(json.dumps(pointer));os.replace(tmp,BASE/"active.json")
 out=ROOT/"docs/team-improvements-20261203";out.mkdir(exist_ok=True)
 (out/"results.json").write_bytes(f.read_bytes())
 print(json.dumps({"version":version,"cities":[(c["city"],c["trips"]) for c in result["cities"]]}))
if __name__=="__main__":
 parser=argparse.ArgumentParser();parser.add_argument("--attachment",type=Path,default=DEFAULT);parser.add_argument("--repeats",type=int,default=20)
 args=parser.parse_args()
 if args.repeats<20:parser.error("At least20 diagnostic replicates")
 run(args.attachment,args.repeats)

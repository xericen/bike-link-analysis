"""Join the uploaded December rack snapshot by unique exact name AND <=30m; never infer ST IDs."""
import csv,hashlib,io,json,math,re,unicodedata
from collections import Counter,defaultdict
from datetime import datetime,timezone
from pathlib import Path
import openpyxl,requests
ROOT=Path(__file__).resolve().parents[2]
SOURCE="https://raw.githubusercontent.com/xericen/bike-link-analysis/ce0934eb70b3af3855742b4e23b7bf845f5b5fb5/빅데/공공자전거 대여소 정보(25.12월 기준).xlsx"
PAGE="https://github.com/xericen/bike-link-analysis/blob/ce0934eb70b3af3855742b4e23b7bf845f5b5fb5/빅데/공공자전거 대여소 정보(25.12월 기준).xlsx"
OUT=ROOT/"data/reference/seoul_capacity_202512.json"
def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def norm(v):return re.sub(r"\s+","",unicodedata.normalize("NFKC",str(v or "")))
def distance(a,b):
 lat1,lon1,lat2,lon2=map(math.radians,(a[0],a[1],b[0],b[1]))
 h=math.sin((lat2-lat1)/2)**2+math.cos(lat1)*math.cos(lat2)*math.sin((lon2-lon1)/2)**2
 return 6371000*2*math.asin(math.sqrt(min(1,h)))
def parse(raw):
 sheet=openpyxl.load_workbook(io.BytesIO(raw),read_only=True,data_only=True).active
 rows=[]
 for r in sheet.values:
  if not isinstance(r[0],(int,float)) or isinstance(r[0],bool):continue
  counts=[r[i] for i in (7,8)]
  if any(v is not None and (not isinstance(v,(int,float)) or v<0 or int(v)!=v) for v in counts):raise ValueError("Invalid rack count")
  if all(v is None for v in counts):raise ValueError("Missing rack counts")
  lat,lon=float(r[4]),float(r[5])
  if not (37<=lat<=38 and 126<=lon<=128):raise ValueError("Invalid coordinates")
  rows.append({"official_number":str(int(r[0])),"name":str(r[1]).strip(),"district":r[2],"latitude":lat,"longitude":lon,
               "lcd_racks":r[7],"qr_racks":r[8],"rack_count":sum(v or 0 for v in counts)})
 if len({r["official_number"] for r in rows})!=len(rows):raise ValueError("Duplicate official number")
 return rows
def match(rows,stations):
 a=defaultdict(list);b=defaultdict(list)
 for r in rows:a[norm(r["name"])].append(r)
 for s in stations:b[norm(s["station_name"])].append(s)
 matched=[];unmatched=[]
 for r in rows:
  key=norm(r["name"]);reason="name_unmatched"
  if len(a[key])>1 or len(b[key])>1:reason="ambiguous_name"
  elif len(b[key])==1:
   s=b[key][0]
   try:d=distance((r["latitude"],r["longitude"]),(float(s["latitude"]),float(s["longitude"])))
   except (TypeError,ValueError):d=None
   if d is None:reason="missing_master_coordinates"
   elif d>30:reason="coordinate_difference_over_30m"
   else:
    matched.append({**r,"station_id":s["station_id"],"coordinate_difference_m":d});continue
  unmatched.append({**r,"reason":reason})
 return matched,unmatched
def run():
 if OUT.exists():raise RuntimeError("Existing snapshot retained; register a new revision instead of overwriting")
 rawfile=ROOT/"data/raw/seoul-stations-202512-github.xlsx"
 if not rawfile.exists():
  r=requests.get(SOURCE,timeout=45);r.raise_for_status();rawfile.parent.mkdir(parents=True,exist_ok=True)
  with rawfile.open("xb") as f:f.write(r.content)
 master=ROOT/"data/individual/seoul/stations.csv"
 rows=parse(rawfile.read_bytes());stations=list(csv.DictReader(master.open()))
 matched,unmatched=match(rows,stations)
 out={"available":True,"snapshot_label":"2025년 12월(팀 업로드 파일명 기준)","source_name":"공공자전거 대여소 정보(25.12월 기준).xlsx",
      "source_url":PAGE,"downloaded_at":datetime.now(timezone.utc).isoformat(),"raw_sha256":digest(rawfile),
      "master_sha256":digest(master),"master_path":str(master.relative_to(ROOT)),"source_rows":len(rows),
      "source_rack_total":sum(r["rack_count"] for r in rows),"matched_rows":len(matched),"matched_rack_total":sum(r["rack_count"] for r in matched),
      "unmatched_reasons":dict(Counter(r["reason"] for r in unmatched)),"stations":matched,"unmatched":unmatched,
      "rule":"Unique NFKC whitespace-normalized name on BOTH sides AND Haversine <=30m. No ST/number conversion, nearest-only or ambiguous matches.",
      "limitation":"거치대 수는 실제 자전거 재고·부족 여부가 아닙니다. 원문 공식 다운로드 URL은 첨부 파일에서 확인되지 않아 팀 업로드 출처로 표시합니다."}
 OUT.write_text(json.dumps(out,ensure_ascii=False,indent=2))
 print(json.dumps({k:v for k,v in out.items() if k not in ("stations","unmatched")},ensure_ascii=False))
if __name__=="__main__":run()

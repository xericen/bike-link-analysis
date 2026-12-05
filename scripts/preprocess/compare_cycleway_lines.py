"""Run only when a verified WGS84 official line file has actually been supplied."""
import argparse,json
from pathlib import Path
from backend.research.cycleway_overlap import overlap
from backend.presentation.connection_review import read
def run(official_path,url,source_date,output):
 if output.exists():raise RuntimeError("Existing result retained")
 data=json.loads(official_path.read_text());result=[]
 review=read("all")
 if not review.get("available"):raise RuntimeError(review.get("message"))
 for r in review["routes"]:
  part=next((s for s in r["segments"] if s["kind"]=="자전거" and s.get("geometry")),None)
  if part:result.append({"city":r["city"],"site_id":r["site_id"],**overlap(part["geometry"],data,url,source_date)})
 output.parent.mkdir(parents=True,exist_ok=True);output.write_text(json.dumps({"rows":result,"official_file":str(official_path)},ensure_ascii=False,indent=2))
if __name__=="__main__":
 p=argparse.ArgumentParser();p.add_argument("--official-lines",type=Path,required=True);p.add_argument("--source-url",required=True);p.add_argument("--source-date",required=True);p.add_argument("--output",type=Path,required=True)
 a=p.parse_args();run(a.official_lines,a.source_url,a.source_date,a.output)

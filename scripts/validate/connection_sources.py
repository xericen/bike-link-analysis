"""Recover missing attachment references ONLY by exact size and SHA; no downloads or replacement."""
import csv,hashlib,json,unicodedata
from pathlib import Path
from scripts.preprocess.build_connection_review import find,sha,ROOT,DEFAULT
def run():
 source=find(DEFAULT,"출처와지문.csv");package=find(DEFAULT,"먼저_보기.html").parent
 candidates=[p for p in DEFAULT.rglob("*") if p.is_file()]
 for base in (ROOT/"data/raw",ROOT/"data/reference",ROOT/"frontend/public/assets/bike-link/individual",ROOT.parent/"src/assets/bike-link/individual"):
  if base.exists():candidates.extend(p for p in base.rglob("*") if p.is_file())
 candidates.extend(p for p in (ROOT/"docs").glob("*.json"))
 bysize={}
 for p in candidates:bysize.setdefault(p.stat().st_size,[]).append(p)
 cache={};rows=[]
 for r in csv.DictReader(source.open(encoding="utf-8-sig")):
  size=int(r["파일크기_B"]);matched=None
  for p in bysize.get(size,[]):
   key=(str(p.resolve()),p.stat().st_mtime_ns)
   if key not in cache:cache[key]=sha(p)
   if cache[key]==r["SHA256"]:matched=p;break
  rows.append({"reference":r["상대경로"],"expected_sha256":r["SHA256"],"status":"exact_match" if matched else "missing_exact_reference",
      "resolved_path":str(matched) if matched else None})
 out={"references":rows,"exact_matches":sum(r["status"]=="exact_match" for r in rows),
      "note":"Current files with different digests are not silently substituted. Source CSV itself is preserved."}
 (ROOT/"docs/team-improvements-20261203/source-resolution.json").write_text(json.dumps(out,ensure_ascii=False,indent=2));print(json.dumps({"exact_matches":out["exact_matches"],"references":len(rows)}))
if __name__=="__main__":run()

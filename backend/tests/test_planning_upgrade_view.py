"""Versioned read-only serving, mutation isolation and stale-input refusal."""
import json
from backend.presentation import planning_upgrade_view as v
from backend.research import method_validation as m
def setup(tmp_path,monkeypatch):
 version="a"*64;base=tmp_path/"derived";folder=base/version;folder.mkdir(parents=True)
 rows={}
 for city in m.CITIES:
  for scope in ("common","individual"):
   rows[city+"-"+scope]={"city":city,"period_start":"2025-12-01" if scope=="common" else "2020-01-01","period_end":"2025-12-31"}
 (folder/"summary.json").write_text(json.dumps({"version":version,"built_at":"fixture","cities":rows}))
 (folder/"inputs.json").write_text("{}")
 (folder/"audit.json").write_text(json.dumps({"passed":True,"version":version,"artifacts":{"summary.json":m.sha(folder/"summary.json"),"inputs.json":m.sha(folder/"inputs.json")}}))
 (base/"active.json").write_text(json.dumps({"version":version}))
 monkeypatch.setattr(v,"BASE",base);v._load.cache_clear()
 return base,folder
def test_scope_and_defensive_copy(tmp_path,monkeypatch):
 base,folder=setup(tmp_path,monkeypatch)
 assert len(v.read()["cities"])==3
 r=v.read("seoul","individual");assert r["period_start"]=="2020-01-01"
 r["cities"].clear();assert len(v.read("seoul","individual")["cities"])==1
 assert not v.read("all","individual")["available"]
def test_modified_artifact_never_reuses_cached_result(tmp_path,monkeypatch):
 base,folder=setup(tmp_path,monkeypatch);assert v.read()["available"]
 pointer=(base/"active.json").read_bytes()
 (folder/"summary.json").write_text("{}")
 assert v.read()["status"]=="refresh_required" and (base/"active.json").read_bytes()==pointer
def test_changed_input_requires_refresh(tmp_path,monkeypatch):
 base,folder=setup(tmp_path,monkeypatch);source=tmp_path/"source.json";source.write_text('{"a":1}')
 monkeypatch.setattr(m,"ROOT",tmp_path)
 meta={"source.json":{"size":source.stat().st_size,"mtime_ns":source.stat().st_mtime_ns,"sha256":m.sha(source)}}
 (folder/"inputs.json").write_text(json.dumps(meta))
 audit=json.loads((folder/"audit.json").read_text());audit["artifacts"]["inputs.json"]=m.sha(folder/"inputs.json");(folder/"audit.json").write_text(json.dumps(audit))
 assert v.read()["available"];source.write_text('{"a":2}')
 assert not v.read()["available"]
def test_partial_version_or_invalid_pointer_not_published(tmp_path,monkeypatch):
 base,folder=setup(tmp_path,monkeypatch)
 (base/"active.json").write_text(json.dumps({"version":"../outside"}))
 assert not v.read()["available"]

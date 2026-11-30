"""Only fixture reports; no production data required."""
import json
from backend.research import usage_discovery_view as v,method_validation as m
def setup(tmp_path,monkeypatch):
    cities={}
    for city in m.CITIES:
        for scope in ("common","individual"):
            cities[city+"-"+scope]={"city":city,"period_start":"2025-12-01" if scope=="common" else "2020-01-01","period_end":"2025-12-31","imbalance":{"groups":[]}}
    (tmp_path/"summary.json").write_text(json.dumps({"built_at":"fixture","cities":cities}))
    (tmp_path/"inputs.json").write_text("{}")
    (tmp_path/"audit.json").write_text(json.dumps({"passed":True,"artifacts":{"summary.json":m.sha(tmp_path/"summary.json")}}))
    (tmp_path/"independent-audit.json").write_text(json.dumps({"passed":True,"artifacts":{},"audit_code_sha256":m.sha(m.ROOT/"scripts/validate/audit_usage_discovery.py")}))
    monkeypatch.setattr(v,"OUT",tmp_path);v._load.cache_clear()
def test_period_selection_and_copy(tmp_path,monkeypatch):
    setup(tmp_path,monkeypatch)
    r=v.read("all","common")
    assert len(r["cities"])==3 and r["period_start"]=="2025-12-01"
    individual=v.read("sejong","individual");assert individual["period_start"]=="2020-01-01"
    individual["cities"].clear();assert len(v.read("sejong","individual")["cities"])==1
    assert not v.read("all","individual")["available"] and not v.read("busan")["available"]
def test_changed_artifact_fails_closed(tmp_path,monkeypatch):
    setup(tmp_path,monkeypatch);assert v.read()["available"]
    (tmp_path/"summary.json").write_text("{}")
    assert not v.read()["available"]
def test_never_recomputes_and_missing_audit_is_visible(tmp_path,monkeypatch):
    setup(tmp_path,monkeypatch)
    from backend.research import usage_discovery as d
    monkeypatch.setattr(d,"neighbors",lambda *a:(_ for _ in ()).throw(AssertionError("computed")))
    assert v.read()["available"]
    (tmp_path/"independent-audit.json").unlink()
    assert not v.read()["available"]

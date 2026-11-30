"""Scope isolation and immutable read-only presentation with local synthetic fixtures."""
import json
from backend.research import station_protocol_view as v,method_validation as m

def setup(tmp_path,monkeypatch):
    rows={}
    for city in m.CITIES:
        for scope in ("common","individual"):
            rows[city+"-"+scope]={"city":city,"scope":scope,"period_start":"2025-12-01" if scope=="common" else "2020-01-01",
                                 "period_end":"2025-12-31","evaluation":{"n":100}}
    (tmp_path/"summary.json").write_text(json.dumps({"built_at":"fixture","cities":rows}))
    (tmp_path/"inputs.json").write_text("{}");(tmp_path/"protocol.json").write_text("{}")
    (tmp_path/"audit.json").write_text(json.dumps({"passed":True,"artifacts":{n:m.sha(tmp_path/n) for n in ("summary.json","inputs.json","protocol.json")}}))
    (tmp_path/"independent-audit.json").write_text(json.dumps({"passed":True,"artifacts":{},"audit_code_sha256":m.sha(m.ROOT/"scripts/validate/audit_station_protocol.py")}))
    monkeypatch.setattr(v,"OUT",tmp_path);v._load.cache_clear()

def test_city_scope_separation_and_defensive_copy(tmp_path,monkeypatch):
    setup(tmp_path,monkeypatch)
    common=v.read("all","common");single=v.read("sejong","individual")
    assert len(common["cities"])==3 and common["period_start"]=="2025-12-01"
    assert single["period_start"]=="2020-01-01" and len(single["cities"])==1
    single["cities"].clear()
    assert len(v.read("sejong","individual")["cities"])==1
    assert not v.read("all","individual")["available"]

def test_changed_or_missing_results_fail_closed(tmp_path,monkeypatch):
    setup(tmp_path,monkeypatch)
    assert v.read("seoul")["available"]
    (tmp_path/"summary.json").write_text("{}")
    assert not v.read("seoul")["available"]
    assert not v.read("busan")["available"]

def test_requests_do_not_run_sampler_or_compute_candidates(tmp_path,monkeypatch):
    setup(tmp_path,monkeypatch)
    from backend.research import station_protocol as protocol
    monkeypatch.setattr(protocol,"evaluate",lambda *a:(_ for _ in ()).throw(AssertionError("computed")))
    monkeypatch.setattr(protocol,"sample",lambda *a,**k:(_ for _ in ()).throw(AssertionError("sampled")))
    assert v.read("daejeon","individual")["available"]

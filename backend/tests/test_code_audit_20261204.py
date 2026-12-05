"""Regression cases for reproduced failures; synthetic files never touch real evidence."""
import hashlib,json
import pytest
from backend.presentation import connection_review as view,connection_routes as routes
from backend.research.cycleway_overlap import overlap
LINE={"type":"LineString","coordinates":[[127,37.5],[127.001,37.5]]}
OFFICIAL={"type":"FeatureCollection","features":[{"geometry":LINE}]}
@pytest.mark.parametrize("payload",[None,[],{"version":None},{"version":123}])
def test_corrupt_pointer_is_unavailable_not_500(tmp_path,monkeypatch,payload):
 (tmp_path/"active.json").write_text(json.dumps(payload))
 monkeypatch.setattr(view,"BASE",tmp_path)
 assert view.read("seoul")["available"] is False
@pytest.mark.parametrize("geometry",[
 {"type":"LineString","coordinates":[[127,137.5],[127.001,137.5]]},
 {"type":"LineString","coordinates":[[100000,400000],[100001,400000]]},
 {"type":"LineString","coordinates":[[127,37.5],[127,37.5]]}])
def test_bad_route_cannot_become_nan_and_100_percent(geometry):
 with pytest.raises(ValueError):overlap(geometry,OFFICIAL,"https://official.example/data","2025-12-01")
@pytest.mark.parametrize("limits",[(float("nan"),),(float("inf"),),(-1,),(),(True,)])
def test_overlap_rejects_invalid_tolerances(limits):
 with pytest.raises(ValueError):overlap(LINE,OFFICIAL,"https://official.example/data","2025-12-01",limits)
def test_metadata_date_is_not_arbitrary_text():
 with pytest.raises(ValueError):overlap(LINE,OFFICIAL,"https://official.example/data","not-a-date")
def test_same_line_still_has_exact_valid_overlap():
 r=overlap(LINE,OFFICIAL,"https://official.example/data","2025-12-01")
 assert r["results"][0]["ratio"]==pytest.approx(1)
 assert r["results"][0]["route_m"]>0
def setup_route(tmp_path,monkeypatch):
 monkeypatch.setattr(routes,"BASE",tmp_path)
 folder=tmp_path/("a"*64);folder.mkdir()
 value={"period":["2025-12-01","2025-12-31"],"rows":[{"city":"seoul","routes":{"bike":{"status":"model_connected","distance_m":10,"duration_s":1,"detour_ratio":1,"snap_max_m":0}}}]}
 path=folder/"results.json";path.write_text(json.dumps(value));routes.activate(folder);routes.load.cache_clear()
 return path
def test_route_doc_edit_cannot_override_verified_bundle(tmp_path,monkeypatch):
 path=setup_route(tmp_path,monkeypatch)
 assert routes.read("seoul")["rows"][0]["routes"]["bike"]["distance_m"]==10
 out=routes.read("seoul");out["rows"][0]["routes"]["bike"]["distance_m"]=999
 assert routes.read("seoul")["rows"][0]["routes"]["bike"]["distance_m"]==10
 path.write_text(path.read_text().replace('10','99'))
 assert not routes.read("seoul")["available"]
def test_route_period_mismatch_not_activated(tmp_path,monkeypatch):
 monkeypatch.setattr(routes,"BASE",tmp_path)
 folder=tmp_path/("b"*64);folder.mkdir()
 (folder/"results.json").write_text(json.dumps({"period":["2026-12-01","2026-12-31"],"rows":[]}))
 with pytest.raises(ValueError):routes.activate(folder)
 assert not (tmp_path/"active.json").exists()

def test_capacity_null_pointer_is_unavailable_not_500(tmp_path,monkeypatch):
 from backend.presentation import station_capacity as capacity
 snapshot=tmp_path/"snapshot.json";snapshot.write_text("{}")
 base=tmp_path/"data/derived/station-capacity";base.mkdir(parents=True)
 (base/"active.json").write_text("null")
 monkeypatch.setattr(capacity,"ROOT",tmp_path);monkeypatch.setattr(capacity,"FILE",snapshot)
 assert not capacity.read("seoul","2025-12-01","2025-12-31")["available"]

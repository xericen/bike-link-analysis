"""Boundary and offline collector regressions, no network or production-file mutation."""
import copy,json
import pytest
from backend.presentation.json_evidence import object_json
from backend.presentation import connection_routes as routes,planning_upgrade_view as planning
from scripts.collect import route_cache as cache
@pytest.mark.parametrize("raw",["null","[]","1",'{"x":NaN}','{"x":Infinity}','{"x":-Infinity}','{"x":1e999}'])
def test_strict_object_boundary(raw):
 with pytest.raises(ValueError):object_json(raw)
def test_audit_null_is_unavailable_not_attribute_error(tmp_path,monkeypatch):
 v="a"*64;folder=tmp_path/v;folder.mkdir()
 (tmp_path/"active.json").write_text(json.dumps({"version":v}));(folder/"inputs.json").write_text("{}");(folder/"audit.json").write_text("null")
 monkeypatch.setattr(planning,"BASE",tmp_path);planning._load.cache_clear()
 assert planning.read()["available"] is False
def confirmed():
 return {"status":"model_connected","distance_m":100,"duration_s":20,"detour_ratio":1.2,"snap_max_m":1}
@pytest.mark.parametrize("key,value",[("distance_m",float("nan")),("distance_m",-1),("duration_s",float("inf")),("snap_max_m",51),("detour_ratio",0)])
def test_confirmed_route_metrics_must_be_finite_and_verified(key,value):
 part=confirmed();part[key]=value
 with pytest.raises(ValueError):routes.validate({"period":["2025-12-01","2025-12-31"],"rows":[{"city":"seoul","routes":{"bike":part}}]})
def test_append_cache_keeps_failure_and_reads_latest_success(tmp_path):
 url="https://example.invalid/route";old=tmp_path/(cache.key(url)+".json");old.write_text('{"code":"RequestFailed"}')
 assert cache.retryable(cache.load(tmp_path,url))
 new=cache.store(tmp_path,url,{"code":"Ok","routes":[]})
 assert old.read_text()=='{"code":"RequestFailed"}' and new!=old
 assert not cache.retryable(cache.load(tmp_path,url))
def test_bad_provider_metrics_never_become_connected():
 body={"code":"Ok","routes":[{"distance":float("nan"),"duration":10}],"waypoints":[{"distance":0},{"distance":0}]}
 assert cache.decode(body,100)["status"]=="unconfirmed"
 body["routes"][0]["distance"]=100
 body["waypoints"][0]["distance"]=float("inf")
 assert cache.decode(body,100)["status"]=="unconfirmed"
def test_repeated_collector_is_idempotent_and_budgeted(tmp_path,monkeypatch):
 from scripts.collect import expand_connection_routes as batch
 monkeypatch.setattr(batch,"ROOT",tmp_path);monkeypatch.setattr(batch,"BASE",tmp_path/"bundles")
 monkeypatch.setattr(batch,"CACHE",tmp_path/"cache");monkeypatch.setattr(routes,"BASE",tmp_path/"bundles")
 for c in ("seoul","daejeon","sejong"):
  f=tmp_path/"data/individual"/c;f.mkdir(parents=True)
  (f/"transit_anchors.csv").write_text("stop_id,name,lat,lon\na,fixture,37.5,127\n")
 plan={"new_sites":[{"site_id":"fixture","latitude":37.501,"longitude":127.001}],"scenario_pool":[]}
 monkeypatch.setattr(batch,"prepared",lambda *a:copy.deepcopy(plan));monkeypatch.setattr(batch.time,"sleep",lambda *a:None)
 calls=[]
 class Response:
  def raise_for_status(self):pass
  def json(self):
   return {"code":"Ok","routes":[{"distance":200,"duration":30}],"waypoints":[{"distance":0},{"distance":0}]}
 def get(*a,**k):calls.append(a[0]);return Response()
 monkeypatch.setattr(batch.requests,"get",get)
 batch.run(1,2);assert len(calls)==2
 batch.run(1,0);assert len(calls)==2
 batch.run(1,0);assert len(calls)==2
 assert routes.read("all")["available"]
 cache.store(batch.CACHE,calls[0],{"code":"RequestFailed"})
 batch.run(1,1);assert len(calls)==3
 assert len(list((tmp_path/"bundles").glob("*/results.json")))>=2

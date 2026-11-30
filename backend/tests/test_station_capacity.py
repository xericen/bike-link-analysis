"""Strict identity joins and separate supply context; no production fixture writes."""
import pytest
from scripts.preprocess.import_seoul_capacity import match
from backend.presentation import station_capacity as c
def row(name="역",lon=127):return {"official_number":"100","name":name,"latitude":37.5,"longitude":lon,"rack_count":10}
def master(sid="ST-a",name="역",lon=127):return {"station_id":sid,"station_name":name,"latitude":37.5,"longitude":lon}
def test_identity_requires_unique_name_and_close_coordinates():
 yes,no=match([row(" 역 ")],[master()]);assert yes[0]["station_id"]=="ST-a" and not no
 assert not match([row()],[master(name="다른역")])[0]
 assert not match([row()],[master(lon=127.01)])[0]
 assert not match([row()],[master(),master("ST-b")])[0]
def test_missing_location_does_not_borrow_uploaded_location():
 m=master();m["latitude"]=""
 yes,no=match([row()],[m]);assert not yes and no[0]["reason"]=="missing_master_coordinates"
def test_ratio_uses_real_observed_days_and_unknown_usage_is_null():
 a={**row(),"station_id":"ST-a"}
 assert c.station_metric(a,{"rental_count":620},31)["rentals_per_rack_per_observed_day"]==2
 assert c.station_metric(a,{},31)["rentals_per_rack_per_observed_day"] is None
 assert c.station_metric(a,{"rental_count":10},0)["rentals_per_rack_per_observed_day"] is None
def test_surrounding_supply_includes_unmatched_snapshot_but_reports_join_count():
 site={"site_id":"g","latitude":37.5,"longitude":127,"rank":1}
 result=c.nearby(site,[{**row(),"station_id":"ST-a"},row(),row(lon=128)])
 assert result["station_count_500m"]==2 and result["rack_total_500m"]==20 and result["id_matched_station_count"]==1
def test_other_city_not_given_seoul_capacity():
 assert not c.read("sejong","2025-12-01","2025-12-31")["available"]
def test_bad_period_is_explicit():
 from fastapi import HTTPException
 with pytest.raises(HTTPException):c.read("seoul","bad","2025-12-31")

def test_frozen_context_invalidates_changed_input_and_isolates_callers(tmp_path,monkeypatch):
 import json
 base=tmp_path/"data/derived/station-capacity";folder=base/("a"*64);folder.mkdir(parents=True)
 source=tmp_path/"input.json";source.write_text('{"v":1}')
 snapshot=tmp_path/"snapshot.json";snapshot.write_text("{}")
 packet={"inputs":{"input.json":{"size":source.stat().st_size,"mtime_ns":source.stat().st_mtime_ns,"sha256":c.digest(source)}},
  "periods":{"2025-12-01~2025-12-31":{"available":True,"stations":{"ST-a":{"rack_count":10}}}}}
 (folder/"bundle.json").write_text(json.dumps(packet));(base/"active.json").write_text(json.dumps({"version":"a"*64,"bundle_sha256":c.digest(folder/"bundle.json")}))
 monkeypatch.setattr(c,"ROOT",tmp_path);monkeypatch.setattr(c,"FILE",snapshot);c._bundle.cache_clear()
 out=c.read("seoul","2025-12-01","2025-12-31","ST-a");assert out["station"]["rack_count"]==10
 out["station"]["rack_count"]=999
 assert c.read("seoul","2025-12-01","2025-12-31","ST-a")["station"]["rack_count"]==10
 source.write_text('{"v":222}')
 assert not c.read("seoul","2025-12-01","2025-12-31")["available"]
def test_numeric_suffix_cannot_establish_identity():
 # An official number is not the suffix of an ST ID.
 yes,no=match([row()],[master("ST-100",name="다른역")])
 assert not yes and no

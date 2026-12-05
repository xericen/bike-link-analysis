import json
import pytest
from backend.research.connection_review import break_even,route_review,score_ranks
from backend.research.cycleway_overlap import overlap
from backend.presentation import connection_review as api
def test_break_even_and_negative_gain():
 assert break_even(20,12,120)==600
 assert break_even(22,26,120)==-120
 assert break_even(None,12,120) is None
 assert break_even(float("nan"),1,120) is None
def test_routes_unknown_and_false_zero():
 r=route_review({"site_id":"a","rank":1,"district":"x","latitude":37,"longitude":127,
  "route":{"status":"anchor_dock_missing"}},"seoul","separate10months")
 assert r["after_minutes"] is None and r["break_even_pickup_return_seconds"] is None
 assert all(x["verdict"]=="미확인" for x in r["assumptions"])
 assert r["official_cycleway_overlap_ratio"] is None and not r["field_verified"]
def test_threshold_full_precision():
 s={"site_id":"a","rank":1,"district":"x","latitude":37,"longitude":127,
  "route":{"status":"model_connected","before_minutes":12.000001,"after_minutes":12,"assumed_pickup_return_seconds":300}}
 assert route_review(s,"seoul","x")["assumptions"][2]["verdict"]=="연계 유리"
def test_candidate_comparison_never_overwrites_original_rank():
 rows=[{"rank":1,"site_id":"a","nearby_rentals_1000m":5,"connection_demand":1},
       {"rank":2,"site_id":"b","nearby_rentals_1000m":3,"connection_demand":8}]
 r=score_ranks(rows);assert r[0]["rank"]==1 and r[0]["connection_rank"]==2 and rows[0]["rank"]==1
def test_reader_refuses_substituted_period_and_unknown_city():
 assert not api.read("seoul","2025-01-01","2025-12-31")["available"]
 with pytest.raises(Exception):api.read("busan")
def test_reader_integrity_and_defensive_copy(tmp_path,monkeypatch):
 import hashlib
 b=tmp_path;v="a"*64;f=b/v;f.mkdir()
 raw=json.dumps({"cities":[{"city":"seoul"}],"routes":[],"inputs":{}}).encode();(f/"results.json").write_bytes(raw)
 (b/"active.json").write_text(json.dumps({"version":v,"sha256":hashlib.sha256(raw).hexdigest()}));monkeypatch.setattr(api,"BASE",b);monkeypatch.setattr(api,"ROOT",tmp_path)
 r=api.read("seoul");assert r["available"];r["cities"].clear();assert len(api.read("seoul")["cities"])==1
 (f/"results.json").write_text("{}");assert not api.read("seoul")["available"]
def test_official_lines_require_geometry_and_union_overlap():
 line={"type":"LineString","coordinates":[[127,37.5],[127.001,37.5]]}
 data={"type":"FeatureCollection","features":[{"geometry":line},{"geometry":line}]}
 r=overlap(line,data,"https://official.example/data","2025-12-01")
 assert all(0<=v["ratio"]<=1 for v in r["results"])
 assert r["results"][0]["ratio"]==pytest.approx(1)
 with pytest.raises(ValueError):overlap(line,{"type":"FeatureCollection","features":[{"geometry":{"type":"Point","coordinates":[127,37.5]}}]},"https://official.example/data","2025")
def test_masking_removes_both_connection_ends():
 from backend.research.connection_masking import retained_connection
 static={"index":{"hidden":0,"a":1,"b":2}}
 flow=[{"home":"hidden","near":"a","count":10},{"home":"a","near":"hidden","count":20},{"home":"b","near":"a","count":3}]
 retained,removed=retained_connection(static,flow,"hidden")
 assert removed==30 and retained.tolist()==[0,0,3]

def test_question_scope_accepts_connection_and_refuses_transfer_count():
 from backend.agents.question_scope import assess
 assert assess("양천아파트와 양천구청 반복 연결구간을 알려줘")[0]=="supported"
 assert assess("근접 비율로 실제 환승자 수를 알려줘")[0]=="data_unavailable"
def test_fallback_preserves_slow_counterexample_and_scope():
 from backend.agents.plain_summary import summarize
 packet={"available":True,"period_label":"공통10개월","cities":[{"candidates":[{"site_id":"grid-a","route":{"anchor_name":"갑천","before_minutes":22.678333,"after_minutes":26.573333}}]}]}
 text=summarize({},[{"tool":"get_project_conclusion","result":packet}],{"date_start":"2025-12-01","date_end":"2025-12-31"})
 assert all(x in text for x in ["갑천","22.7","26.6","연계가 느림","공통10개월","미확인"])
def test_same_pool_masking_fixture_excludes_hidden_endpoint_data():
 from backend.tests.test_planning_upgrades import fixture
 from backend.research.connection_masking import evaluate
 static,graph,target=fixture();sid=target["station_id"]
 flow=[{"home":sid,"near":"a","count":999},{"home":"b","near":sid,"count":999},{"home":"b","near":"a","count":5}]
 row=evaluate(static,graph,target,"seoul",50,flow)
 assert row["removed_connection_trips"]==1998 and row["hidden_connection_feature"]==0
 assert len({v["candidate_count"] for v in row["methods"].values()})==1

"""Do not promote unavailable, mismatched-period or mismatched-coordinate evidence."""
import pytest
from fastapi import HTTPException
from backend.presentation import candidate_notes as n
ROW={"site_id":"grid-1-2","latitude":37.5,"longitude":127.,"nearest_station_distance_m":322.4,"nearby_rentals_1000m":1234,"facilities_within_500m":0}
def test_notes_use_actual_counts_and_never_claim_field_verification():
    r=n.note(ROW)
    assert "1,234건" in r["reason"] and "0개" in r["reason"]
    assert r["route_status"]=="evidence_unlinked" and r["field_label"]=="현장·허가 미확인"
    assert n.number(None)=="미확보" and n.number(float("nan"))=="미확보"
def test_period_city_coordinate_and_id_must_all_match():
    p=[{"city":"seoul","period_start":"2025-01-01","period_end":"2025-12-31","candidates":[{**ROW,"route":{"status":"model_connected"}}]}]
    assert n.matching_route(ROW,p,"seoul","2025-01-01","2025-12-31")
    assert n.matching_route(ROW,p,"seoul","2025-12-01","2025-12-31") is None
    assert n.matching_route(ROW,p,"daejeon","2025-01-01","2025-12-31") is None
    assert n.matching_route({**ROW,"longitude":128},p,"seoul","2025-01-01","2025-12-31") is None
def test_connected_is_model_only_and_unconfirmed_is_not_failure():
    assert n.note(ROW,{"route":{"status":"model_connected"}})["route_label"]=="경로 모델 확인"
    assert "실제 통행·설치 검증이 아닙니다" in n.note(ROW,{"route":{"status":"model_connected"}})["route_note"]
    assert n.note(ROW,{"route":{"status":"route_unconfirmed"}})["route_label"]=="경로 추가 확인"
def test_common_period_does_not_borrow_full_period_routes(monkeypatch):
    from backend.presentation import individual
    from backend.services import planning
    monkeypatch.setattr(individual,"matches",lambda *a:False)
    monkeypatch.setattr(planning,"prepared",lambda *a:{"available":True,"city":"seoul","date_start":"2025-12-01","date_end":"2025-12-31","new_sites":[ROW]})
    r=n.read("seoul","2025-12-01","2025-12-31")
    assert r["cities"][0]["candidates"][0]["route_status"]=="evidence_unlinked"
def test_wrong_prepared_period_fails_closed(monkeypatch):
    from backend.presentation import individual
    from backend.services import planning
    monkeypatch.setattr(individual,"matches",lambda *a:False)
    monkeypatch.setattr(planning,"prepared",lambda *a:{"available":True,"city":"seoul","date_start":"2025-01-01","date_end":"2025-12-31","new_sites":[ROW]})
    with pytest.raises(HTTPException) as e:n.read("seoul","2025-12-01","2025-12-31")
    assert e.value.status_code==409
def test_highlight_only_uses_same_station_in_opposite_existing_top_lists():
    row={"station_id":"A","station_name":"대여소A","same_direction_days":30,"observed_days":31,"observed_months":1}
    groups=[{"window":"morning","direction":"대여 우세","top":[row]},{"window":"evening","direction":"반납 우세","top":[{**row,"same_direction_days":27}]}]
    h=n.highlight(groups)
    assert "30/31일 대여 우세" in h["text"] and "27/31일 반납 우세" in h["text"]
    fallback=n.highlight([groups[0],{**groups[1],"top":[{**row,"station_id":"B"}]}])
    assert fallback["kind"]=="observed_direction" and "오후" not in fallback["text"]
    assert n.highlight([]) is None
def test_invalid_query_is_explicit():
    with pytest.raises(HTTPException):n.read("busan","2025-01-01","2025-12-31")
    with pytest.raises(HTTPException):n.read("seoul","invalid","2025-12-31")

"""Evidence gates must never turn files or observational sensitivity into verified field facts."""
import hashlib,json
from pathlib import Path
import pytest
from backend.research.evidence_intake import validate_record
from backend.research.evidence_dashboard import build
ROOT=Path(__file__).resolve().parents[2]
def field(tmp_path):
    p=tmp_path/"visit.txt";p.write_text("test fixture, not real field evidence")
    return {"kind":"field","city":"seoul","site_id":"fixture-site","visit_at":"2026-11-24","observer":"fixture","path_passable":True,
            "site_permission":True,"attachments":[{"path":p.name,"sha256":hashlib.file_digest(p.open("rb"),"sha256").hexdigest()}]}
def test_file_checks_do_not_certify_field_truth(tmp_path):
    r=validate_record(field(tmp_path),tmp_path)
    assert r["file_checks_passed"] and r["verified"] is False
    assert not validate_record(field(tmp_path),tmp_path,candidates={("daejeon","other")})["file_checks_passed"]
def test_empty_or_false_fields_and_missing_attachments_are_not_approved(tmp_path):
    r=field(tmp_path);r.update(path_passable=False,site_permission="",attachments=[])
    check=validate_record(r,tmp_path)
    assert not check["file_checks_passed"] and len(check["errors"])>=3
def test_attachment_hash_or_path_cannot_be_forged(tmp_path):
    r=field(tmp_path);r["attachments"][0]["sha256"]="0"*64
    assert not validate_record(r,tmp_path)["file_checks_passed"]
    r["attachments"][0]["path"]="../outside.txt"
    assert not validate_record(r,tmp_path)["file_checks_passed"]
def test_current_timetable_cannot_certify_historical_period(tmp_path):
    r=field(tmp_path);r.update(kind="journeys",effective_start="2026-01-01",effective_end="2026-12-31",
      weekday_definition="DAY/SAT/END",intermediate_times=True,source_url="https://official.example")
    assert not validate_record(r,tmp_path)["file_checks_passed"]
    r.update(effective_start="2025-01-01",effective_end="2025-12-31")
    assert validate_record(r,tmp_path)["file_checks_passed"]
    r["intermediate_times"]=False
    assert not validate_record(r,tmp_path)["file_checks_passed"]
def test_inventory_and_effects_cannot_mix_periods(tmp_path):
    r=field(tmp_path);r.update(kind="inventory",period_start="2026-01-01",period_end="2026-02-01",station_id="fixture",
                             capacity=10,inventory_log="attached")
    assert not validate_record(r,tmp_path)["file_checks_passed"]
    r.update(kind="effects",installed_at="2025-06-01",comparison_region="fixture",before_start="2025-05-01",
      before_end="2025-06-05",after_start="2025-06-01",after_end="2025-07-01",confounders="fixture")
    assert not validate_record(r,tmp_path)["file_checks_passed"]
@pytest.mark.parametrize("city",["all","seoul","daejeon","sejong"])
def test_four_blockers_show_real_followup_without_operational_override(city):
    d=build(city);rows={r["key"]:r for r in d["blockers"]}
    assert len(rows)==4 and all(r.get("checks") for r in rows.values())
    effects=rows["effects"]["sensitivity_rows"]
    assert len(effects)==55 and not any(r["causal_effect_verified"] for r in effects)
    assert not d["operational_update"] and not d["field_verified"]
def test_opening_sensitivity_reproduces_existing_observations():
    prior=json.loads((ROOT/"docs/visibility-20261123/opening-events.json").read_text())
    new=json.loads((ROOT/"docs/verification-20261124/opening-robustness.json").read_text())
    lookup={r["station_id"]:r for r in prior["all_events"]}
    for r in new["cases"]:
        assert r["observed_difference_daily"]==pytest.approx(lookup[r["station_id"]]["difference_in_changes_daily"])
        assert r["placebo_adjusted_difference_daily"]==pytest.approx(r["observed_difference_daily"]-r["pre_placebo_difference_daily"])
    assert new["sign_change_count"]==sum(r["sign_changes_after_placebo"] for r in new["cases"])
    assert new["interval_contains_zero_count"]==sum(r["interval_contains_zero"] for r in new["cases"])
def test_new_question_protocol_matches_archived_questions():
    p=ROOT/"docs/verification-20261124"
    protocol=json.loads((p/"solar-protocol.json").read_text())
    # Historical run hashes identify that evaluation version; future UI/summary changes may differ.
    for file,digest in protocol["checker_sha256"].items():
        assert len(digest)==64 and all(ch in "0123456789abcdef" for ch in digest)
    for city,question in protocol["questions"].items():
        saved=json.loads((p/("solar-new-"+city+".json")).read_text())
        assert saved["question"]==question and saved["http_status"]==200
    summary=json.loads((p/"solar-new-summary.json").read_text())
    assert summary["scenario_count"]==3 and summary["manual_review_complete"]
    assert summary["general_accuracy_claimed"] is False

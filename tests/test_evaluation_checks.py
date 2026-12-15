"""评测清单与场景报告的回归检查。"""
import csv
import json
import os

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EVALUATION = os.path.join(ROOT, "evaluation")
REPORTS = os.path.join(EVALUATION, "reports")
MANIFEST = os.path.join(EVALUATION, "manifest.csv")

import sys

sys.path.insert(0, os.path.join(EVALUATION, "scenarios"))
import failure_branches  # noqa: E402


def load_rows():
    with open(MANIFEST, encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


# ---------------- 评测清单 ----------------
def test_manifest_has_both_purposes():
    rows = load_rows()
    assert {row["purpose"] for row in rows} == {"main_case", "perception"}
    assert sum(1 for row in rows if row["purpose"] == "main_case") == 6
    assert sum(1 for row in rows if row["purpose"] == "perception") == 12


def test_manifest_assets_are_unique():
    ids = [row["asset_id"] for row in load_rows()]
    assert len(ids) == len(set(ids))


def test_manifest_sources_point_to_annotation_files():
    for row in load_rows():
        assert os.path.isfile(os.path.join(ROOT, row["source"]))


def test_main_case_rows_carry_event_id_and_range():
    for row in load_rows():
        if row["purpose"] != "main_case":
            continue
        assert row["event_id"].startswith("EVT-")
        assert float(row["end_time"]) > float(row["start_time"])
        assert row["role"] in ("positive", "similar_negative", "insufficient")


def test_perception_rows_have_no_range():
    for row in load_rows():
        if row["purpose"] != "perception":
            continue
        assert row["start_time"] == "" and row["end_time"] == ""
        assert row["event_id"] == ""


@pytest.mark.parametrize("sample_id,expected", [
    ("0_te10", "0_safe_walkway_violation"),
    ("4_te15", "4_safe_walkway"),
])
def test_lock_rows_map_to_label_dir(sample_id, expected):
    rows = {row["asset_id"]: row for row in load_rows()}
    assert rows["VID-SAFE-" + sample_id]["label_dir"] == expected


# ---------------- 失败分支分类 ----------------
def test_decide_never_concludes_on_tool_failure():
    result = failure_branches.decide({
        "get_event_evidence": {"evidence_status": "tool_failed", "error": "timeout"},
    })
    assert result["status"] == "review_required"
    assert result["decision"] is None
    assert result["reason"] == "tool_failed"


def test_decide_marks_not_found_separately():
    result = failure_branches.decide({
        "get_permit": {"evidence_status": "not_found", "error": None},
    })
    assert result["status"] == "review_required"
    assert result["reason"] == "not_found"


def test_decide_ok_when_all_sufficient():
    result = failure_branches.decide({
        "get_event_evidence": {"evidence_status": "sufficient", "error": None},
    })
    assert result["status"] == "ok"


# ---------------- 场景报告 ----------------
def read_report(name):
    path = os.path.join(REPORTS, name)
    if not os.path.isfile(path):
        pytest.skip("报告未生成: {}".format(name))
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def test_rule_version_report_passes_expectations():
    data = read_report("rule_version_cases.json")
    assert data["checks"]["passed"] is True
    rows = {}
    with open(os.path.join(REPORTS, "rule_version_cases.csv"),
              encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            rows[(row["case_id"], row["applied_version"])] = row["decision"]
    assert rows[("RV-01", "v1.0")] == "alert"
    assert rows[("RV-01", "v2.0")] == "no_alert"
    assert rows[("RV-02", "v2.0")] == "alert"


def test_scenario_reports_all_passed():
    for name, key in (("locate.json", "passed"),
                      ("mcp_protocol.json", "passed"),
                      ("failure_branches.json", "checks")):
        data = read_report(name)
        value = data[key]
        if isinstance(value, dict):
            value = value["passed"]
        assert value is True, name
    noise = read_report("noise_robustness.json")
    assert noise["missing_audio_branch"]["has_speech_missing"] is True
    boundary = read_report("boundary_cases.json")
    assert boundary["system_branch_all_insufficient"] is True
    assert boundary["real_flagged"] == 0

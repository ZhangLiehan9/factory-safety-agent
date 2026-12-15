import csv
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "src", "eval"))

import failure_branches  # noqa: E402
import rule_version_cases  # noqa: E402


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


def test_rule_version_rows_pass_expectations():
    path = os.path.join(ROOT, "src", "eval", "rule_version_cases.json")
    if not os.path.isfile(path):
        pytest.skip("未生成 rule_version_cases.json")
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    assert data["checks"]["passed"] is True


def test_rule_version_short_does_not_alert_under_v2():
    rows = {}
    with open(os.path.join(ROOT, "src", "eval", "rule_version_cases.csv"),
              encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            rows[(row["case_id"], row["applied_version"])] = row["decision"]
    assert rows[("RV-01", "v1.0")] == "alert"
    assert rows[("RV-01", "v2.0")] == "no_alert"
    assert rows[("RV-02", "v2.0")] == "alert"

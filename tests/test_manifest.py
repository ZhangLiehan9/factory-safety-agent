import csv
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "src", "eval"))

import build_manifest  # noqa: E402

MANIFEST = os.path.join(ROOT, "src", "eval", "manifest.csv")


def load_rows():
    with open(MANIFEST, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def test_manifest_has_both_purposes():
    rows = load_rows()
    purposes = {r["purpose"] for r in rows}
    assert purposes == {"main_case", "perception"}
    assert sum(1 for r in rows if r["purpose"] == "main_case") == 6
    assert sum(1 for r in rows if r["purpose"] == "perception") == 12


def test_manifest_assets_are_unique():
    rows = load_rows()
    ids = [r["asset_id"] for r in rows]
    assert len(ids) == len(set(ids))


def test_main_case_rows_carry_event_id_and_range():
    for row in load_rows():
        if row["purpose"] != "main_case":
            continue
        assert row["event_id"].startswith("EVT-")
        assert float(row["end_time"]) > float(row["start_time"])
        assert row["role"] in ("positive", "similar_negative", "insufficient")


def test_perception_rows_have_no_range():
    """感知集只有目录标签，不能凭空造区间——那是主案例才有的东西。"""
    for row in load_rows():
        if row["purpose"] != "perception":
            continue
        assert row["start_time"] == "" and row["end_time"] == ""
        assert row["event_id"] == ""


def test_role_matches_dataset_label():
    for row in load_rows():
        if row["label"] == "unsafe":
            assert row["role"] in ("positive", "insufficient")
        else:
            assert row["role"] == "similar_negative"


@pytest.mark.parametrize("sample_id,expected", [
    ("0_te10", "0_safe_walkway_violation"),
    ("4_te15", "4_safe_walkway"),
])
def test_lock_rows_map_to_label_dir(sample_id, expected):
    rows = {r["asset_id"]: r for r in load_rows()}
    assert rows["VID-SAFE-" + sample_id]["label_dir"] == expected

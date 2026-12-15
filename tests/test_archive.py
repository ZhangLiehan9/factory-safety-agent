import json
import os

import pytest

from safety_agent import config
from safety_agent.archive import Archive, Releases


def test_archive_index_has_all_sections():
    archive = Archive()
    assert archive.sop_versions() == ["v1.0", "v2.0", "v3.0"]
    assert archive.sop_clauses("v2.0")["1"].startswith("人员越过划定的安全通道边界且持续超过 5 秒")
    assert len(archive.devices()) == 4
    assert archive.device("DEV-A01")["area_id"] == "AREA-A"
    assert archive.sop("v3.0")["effective_from"] == "2026-04-01"


def test_archive_work_orders_and_permits():
    archive = Archive()
    assert archive.work_order_for_event("EVT-0_te21-001")["work_order_id"] == "WO-20260310-01"
    assert archive.work_order_for_event("EVT-0_te23-001") is None
    assert archive.work_order_state("EVT-0_te23-001") == "missing_business"
    assert archive.permits_for("WO-20260410-01")
    assert archive.permits_for("WO-20260310-01") == []


def test_history_rows_include_new_record():
    rows = Archive().history_rows()
    ids = [row["id"] for row in rows]
    assert ids == ["EVT-H01", "EVT-H02", "EVT-H03", "EVT-H04"]
    h04 = next(row for row in rows if row["id"] == "EVT-H04")
    assert h04["device"] == "DEV-A01" and h04["asset"] == "0_te22"
    assert (h04["start"], h04["end"]) == (1.0, 5.0)
    assert h04["kind"] == "同类通道样例" and h04["simulated"] is True


def test_release_compare_accepts_only_known_v3_candidate(tmp_path):
    archive = Archive()
    releases = Releases(archive, state_dir=str(tmp_path))
    candidate = releases.candidate_document()
    result = releases.compare(candidate)
    assert result["concept"] == "作业许可"
    assert result["effective"] == "2026-04-01"
    assert result["changes"] == [{"clause": "4", "before": None,
                                  "after": "AREA-A 检修须核对检修工单、作业许可有效期及许可覆盖区域。仅供模拟。",
                                  "change": "新增"}]
    altered = candidate.replace("仅供模拟。", "请尽快提交审核。")
    assert "error" in releases.compare(altered)


def test_release_review_publishes_once(tmp_path):
    archive = Archive()
    releases = Releases(archive, state_dir=str(tmp_path))
    assert releases.audit() == []
    assert releases.published() is False
    candidate = releases.candidate_document()

    with pytest.raises(ValueError):
        releases.review(candidate, "接受", "  ", "缺少审核人")
    rejected = releases.review(candidate, "拒绝", "测试审核人", "先记录拒绝")
    assert rejected["decision"] == "拒绝"
    assert releases.published() is False

    accepted = releases.review(candidate, "接受", "测试审核人", "临时目录内接受")
    assert accepted["decision"] == "接受"
    assert releases.published() is True
    with pytest.raises(ValueError):
        releases.review(candidate, "接受", "测试审核人", "重复生效")
    assert os.path.isfile(os.path.join(str(tmp_path), "audit.json"))


def test_default_state_uses_seed_release():
    releases = Releases(Archive())
    audit = releases.audit()
    assert audit and audit[0]["decision"] == "接受"
    assert releases.published() is True
    assert json.load(open(config.RELEASES_SEED, encoding="utf-8"))[0]["sha256"] == \
        releases.candidate_sha256()

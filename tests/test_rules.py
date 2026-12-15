import pytest

from safety_agent.rules import (
    PERMIT_MISSING,
    assess_channel,
    channel_rule,
    permit_valid,
    require_permit,
    required_evidence,
    rule_summary,
    select_version,
)


def test_channel_rule_versions_follow_effective_dates():
    assert channel_rule("2024-12-31") is None
    assert channel_rule("2025-01-01")["version"] == "v1.0"
    assert channel_rule("2025-12-31")["version"] == "v1.0"
    assert channel_rule("2026-01-01")["version"] == "v2.0"
    assert channel_rule("2026-04-10")["version"] == "v2.0"  # 通道门槛不随 v3 改变


def test_channel_boundary_cases():
    assert assess_channel("2025-12-31", crossing=True)["decision"] == "alert"
    assert assess_channel("2026-01-01", crossing=True, seconds=5)["decision"] == "no_alert"
    assert assess_channel("2026-01-01", crossing=True, seconds=5.01)["decision"] == "alert"
    result = assess_channel("2024-12-31", crossing=False)
    assert result["decision"] == "review_required"
    assert "applicable_rule" in result["missing"]


def test_channel_reports_missing_instead_of_guessing():
    assert "confirmed_crossing" in assess_channel("2026-03-10")["missing"]
    result = assess_channel("2026-03-10", crossing=True)
    assert result["decision"] == "review_required"
    assert result["missing"] == ["confirmed_crossing_duration"]
    assert assess_channel("2026-03-10", crossing=False, gap="business")["missing"] == [
        "authorization_work_order"]
    assert assess_channel("2026-03-10", crossing=False, gap="visual")["missing"] == [
        "judgeable_video"]


def test_channel_rejects_negative_duration():
    with pytest.raises(ValueError):
        assess_channel("2026-03-10", crossing=True, seconds=-1)


def test_sop_version_selection_respects_publication():
    assert select_version("2024-12-31", v3_published=True) is None
    assert select_version("2025-06-10", v3_published=True)["version"] == "v1.0"
    assert select_version("2026-03-10", v3_published=True)["version"] == "v2.0"
    assert select_version("2026-04-10", v3_published=False)["version"] == "v2.0"
    assert select_version("2026-04-10", v3_published=True)["version"] == "v3.0"


def test_permit_rules_only_for_v3_area_a_maintenance():
    assert require_permit("v3.0", "AREA-A", "检修") is True
    assert require_permit("v2.0", "AREA-A", "检修") is False
    assert require_permit("v3.0", "AREA-B", "检修") is False
    assert require_permit("v3.0", "AREA-A", "巡检") is False
    assert permit_valid({"area": "AREA-A", "valid": True,
                         "start": "2026-04-01", "end": "2026-04-10"}, "AREA-A", "2026-04-05")
    assert not permit_valid({"area": "AREA-A", "valid": True,
                             "start": "2026-04-01", "end": "2026-04-10"}, "AREA-A", "2026-04-11")


def test_rule_summary_versions_and_missing_permit():
    old = rule_summary("2025-06-10", "AREA-A", "检修", v3_published=True)
    assert old["version"] == "v1.0" and old["check_permit"] is False and old["missing"] == []
    mid = rule_summary("2026-03-10", "AREA-A", "检修", v3_published=True)
    assert mid["version"] == "v2.0" and mid["check_permit"] is False
    new = rule_summary("2026-04-10", "AREA-A", "检修", v3_published=True)
    assert new["version"] == "v3.0" and new["version_no"] == 3
    assert new["check_permit"] is True and new["missing"] == [PERMIT_MISSING]
    assert rule_summary("2026-04-10", "AREA-A", "检修", v3_published=False)["version"] == "v2.0"
    ok = rule_summary("2026-04-10", "AREA-A", "检修", v3_published=True,
                      permit={"area": "AREA-A", "valid": True, "start": "2026-04-01",
                              "end": "2026-04-10"})
    assert ok["check_permit"] is True and ok["missing"] == []
    assert rule_summary("2024-12-31", "AREA-A", "检修", v3_published=True)["error"] == "无适用版本"


def test_required_evidence_by_version():
    assert required_evidence("walkway_violation", "v2.0", "AREA-A") == ["work_order"]
    assert required_evidence("walkway_violation", "v3.0", "AREA-A") == ["work_order", "permit"]
    assert required_evidence("walkway_violation", "v3.0", "AREA-B") == ["work_order"]

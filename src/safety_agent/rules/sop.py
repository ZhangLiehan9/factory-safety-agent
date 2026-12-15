"""规则引擎：SOP 版本选择、通道越界时长门槛与作业许可判定。

合并自原先分散的两套实现：
- 通道规则（v1.0 越界即告警 / v2.0 持续超过 5 秒才告警）：``channel_rule`` / ``assess_channel``
- 版本选择与检修许可（v3.0 起 AREA-A 检修另需作业许可）：``select_version`` / ``rule_summary``

判定一律按「事发日期」选版本；v3.0 只有在审核记录中出现「接受」且候选文档
sha256 一致时才算已发布（见 ``archive.releases``）。
"""
from __future__ import annotations

from datetime import date
from math import isfinite

from .. import config

SOP_VERSIONS = (
    {"version": "v1.0", "number": 1, "effective_from": "2025-01-01"},
    {"version": "v2.0", "number": 2, "effective_from": "2026-01-01"},
    {"version": "v3.0", "number": 3, "effective_from": "2026-04-01"},
)
CROSSING_THRESHOLD_SECONDS = 5.0
PERMIT_MISSING = "作业许可及覆盖范围"
NO_RULE_MESSAGE = "无适用版本"


def _as_date(value):
    return value if isinstance(value, date) else date.fromisoformat(str(value))


def select_version(day, v3_published=False):
    """按事发日期与 v3 发布状态返回适用 SOP 版本；早于 2025-01-01 返回 None。"""
    occurred = _as_date(day)
    if occurred < date(2025, 1, 1):
        return None
    if occurred < date(2026, 1, 1):
        return dict(SOP_VERSIONS[0])
    if occurred >= date(2026, 4, 1) and v3_published:
        return dict(SOP_VERSIONS[2])
    return dict(SOP_VERSIONS[1])


def channel_rule(occurred_on):
    """通道越界的时长门槛规则（与 SOP 版本解耦，v3 不改变通道门槛）。"""
    occurred = _as_date(occurred_on)
    if occurred < date(2025, 1, 1):
        return None
    if occurred < date(2026, 1, 1):
        return {"version": "v1.0", "clause": "第 1 条", "effective_on": "2025-01-01"}
    return {"version": "v2.0", "clause": "第 1 条", "effective_on": "2026-01-01"}


def assess_channel(occurred_on, *, crossing=None, seconds=None, gap=None):
    """通道越界事件判定。

    crossing: 是否确认越界；seconds: 确认越界的持续秒数；
    gap: 缺证维度（"business" 缺授权工单 / "visual" 缺可判读画面）。
    无法判定时返回 ``review_required`` 与缺失项列表，不给出结论。
    """
    rule = channel_rule(occurred_on)
    missing = {"business": ["authorization_work_order"],
               "visual": ["judgeable_video"]}.get(gap, [])
    if rule is None:
        missing.append("applicable_rule")
    if gap != "visual" and crossing is None:
        missing.append("confirmed_crossing")
    if rule and rule["version"] == "v2.0" and crossing is True:
        if seconds is None:
            missing.append("confirmed_crossing_duration")
        elif not isfinite(seconds) or seconds < 0:
            raise ValueError("Crossing duration must be finite and non-negative")
    if missing:
        return {"rule": rule, "decision": "review_required", "missing": missing}
    alert = crossing is True and (
        rule["version"] == "v1.0" or seconds > CROSSING_THRESHOLD_SECONDS)
    return {"rule": rule, "decision": "alert" if alert else "no_alert", "missing": []}


def require_permit(version, area, job):
    """v3.0 起，AREA-A 的检修作业需另核作业许可与覆盖区域。"""
    return version == "v3.0" and area == "AREA-A" and job == "检修"


def permit_valid(permit, area, day):
    if not permit:
        return False
    return bool(permit.get("area") == area and permit.get("valid")
                and str(permit.get("start", "9999")) <= str(day) <= str(permit.get("end", "")))


def rule_summary(day, area, job, permit=None, v3_published=False):
    """按事发日给出适用版本与许可要求（工具 check_rule / lookup_applicable_rule 共用）。"""
    day = str(day)
    version = select_version(day, v3_published)
    if version is None:
        return {"error": NO_RULE_MESSAGE}
    needed = require_permit(version["version"], area, job)
    ok = permit_valid(permit, area, day)
    return {
        "version": version["version"],
        "version_no": version["number"],
        "day": day,
        "area": area,
        "job": job,
        "check_permit": needed,
        "missing": [PERMIT_MISSING] if needed and not ok else [],
        "source": "SOP_v{}.0.md".format(version["number"]),
    }


def required_evidence(event_type, version, area):
    """tool lookup_applicable_rule 返回的必查项。"""
    items = ["work_order"]
    if version == "v3.0" and area == "AREA-A":
        items.append("permit")
    return items

"""事件卡派生：由事件真源 + 模拟档案推导事件卡（不手写第二份事件数据）。

事件卡字段：
- ``status``：``review_required``（待核验）或 ``no_alert``（同机位安全反例）
- ``pending``：当前还缺哪些证据才能下结论
- ``evidence``：原片 URI、区间与播放链接
- ``rule``：模拟事发日适用的通道规则（v1.0 / v2.0）
- ``work_order_id``：档案里的授权工单（缺失则为 None）
"""
from __future__ import annotations

from .. import config
from ..rules import channel_rule

CROSSING_PENDING = ("confirmed_crossing", "confirmed_crossing_duration")


def pending_for(event, work_order):
    """按事件角色与证据状态给出待核验项。"""
    role = event.get("sample_role")
    if role == "insufficient" or event.get("insufficient_reason") == "target_not_judgeable":
        return ["judgeable_video"]
    if role == "similar_negative":
        return []
    if not work_order:
        return ["authorization_work_order"]
    return list(CROSSING_PENDING)


def build_card(event, archive, simulation_date=None):
    day = simulation_date or config.SIMULATION_DATE
    work_order = archive.work_order_for_event(event["event_id"])
    pending = pending_for(event, work_order)
    rule = channel_rule(day)
    sop = archive.sop(rule["version"]) if rule else None
    status = "no_alert" if event.get("sample_role") == "similar_negative" else "review_required"
    card = {
        "status": status,
        "event_id": event["event_id"],
        "camera_id": event.get("camera_id"),
        "device_id": event.get("device_id"),
        "observations": list(event.get("observations") or []),
        "evidence": {
            "asset_id": event["asset_id"],
            "source_uri": event["video_uri"],
            "start_ms": round(float(event["start_time"]) * 1000),
            "end_ms": round(float(event["end_time"]) * 1000),
            "time_base": event.get("time_base", "original_video"),
            "playback_url": config.playback_url(event),
        },
        "rule": {
            "version": rule["version"],
            "clause": rule["clause"],
            "effective_on": rule["effective_on"],
            "simulated": True,
            "trigger": "confirmed_crossing_longer_than_5_seconds",
            "original": (sop or {}).get("file", "SOP_v2.0.docx"),
        },
        "work_order_id": (work_order or {}).get("work_order_id") or None,
        "pending": pending,
    }
    if work_order:
        card["work_order_original"] = "工单记录.xlsx#{}".format(work_order.get("work_order_id"))
    return card


def build_cards(events, archive, simulation_date=None):
    """events 可以是 EventStore 或事件列表，返回 {event_id: card}。"""
    items = events.events if hasattr(events, "events") else events
    return {event["event_id"]: build_card(event, archive, simulation_date)
            for event in items}

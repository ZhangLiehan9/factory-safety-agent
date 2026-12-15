"""事件卡模型：校验事件真源 data/events/events.json。

约定（schema_version 1.1）：
- 时间一律是原片时间，``time_base=original_video``，派生片段用 ``offset_from_original``；
- ``event_id`` 形如 ``EVT-<原样本ID>-001``，重跑不漂移；
- ``video_uri`` 用 ``saferaw://<split>/<label_dir>/<file>``，与机器无关；
- ``evidence_status`` 区分 ``sufficient`` / ``insufficient`` / ``not_found`` / ``tool_failed``；
- 画面可见事实（``facts``）与模型推断（``inferences``）分字段，``label_source`` 标明来源。
"""
from __future__ import annotations

EVENT_ID_PREFIX = "EVT-"
EVIDENCE_STATES = ("sufficient", "insufficient", "not_found", "tool_failed")
SAMPLE_ROLES = ("positive", "similar_negative", "insufficient", "catalog")
REQUIRED_FIELDS = (
    "event_id", "asset_id", "video_uri", "start_time", "end_time",
    "time_base", "evidence_status", "event_type",
)


def validate_event(event):
    """返回事件的问题列表；空列表表示通过。"""
    problems = []
    for field in REQUIRED_FIELDS:
        if event.get(field) in (None, ""):
            problems.append("缺少字段 {}".format(field))
    event_id = str(event.get("event_id") or "")
    if not event_id.startswith(EVENT_ID_PREFIX):
        problems.append("event_id 前缀不是 {}".format(EVENT_ID_PREFIX))
    if event.get("evidence_status") not in EVIDENCE_STATES:
        problems.append("evidence_status 非法: {}".format(event.get("evidence_status")))
    role = event.get("sample_role")
    if role is not None and role not in SAMPLE_ROLES:
        problems.append("sample_role 非法: {}".format(role))
    try:
        if float(event.get("end_time", 0)) <= float(event.get("start_time", 0)):
            problems.append("区间非法")
    except (TypeError, ValueError):
        problems.append("时间区间不是数值")
    uri = str(event.get("video_uri") or "")
    if not uri.startswith("saferaw://"):
        problems.append("video_uri 不是 saferaw:// 协议")
    for frame in event.get("keyframes") or []:
        if frame.get("status") == "ok" and not frame.get("path"):
            problems.append("关键帧标记 ok 但没有路径: {}".format(frame.get("time")))
    return problems


def validate_payload(payload):
    """校验整个 events.json；返回 (problems, events)。"""
    problems = []
    events = payload.get("events") or []
    if payload.get("total") != len(events):
        problems.append("total 与 events 数量不一致")
    seen = set()
    for event in events:
        event_id = event.get("event_id")
        if event_id in seen:
            problems.append("event_id 重复: {}".format(event_id))
        seen.add(event_id)
        for item in validate_event(event):
            problems.append("{}: {}".format(event_id, item))
    return problems, events

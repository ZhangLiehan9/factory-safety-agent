"""MCP 工具实现（与 HTTP 接口共用同一套上下文）。

工具返回统一带 ``is_simulated``（业务记录为模拟档案）；查不到返回
``status=not_found``，不让下游把「没查到」当成「服务失败」。
"""
from __future__ import annotations

from datetime import datetime

from .. import config
from ..graph.neo4j_client import graph_records
from ..rules import required_evidence, rule_summary, select_version


def _found(facts, evidence=None):
    return {"status": "ok", "facts": facts, "evidence": evidence or [], "is_simulated": True}


def _not_found():
    return {"status": "not_found", "facts": {}, "evidence": [], "is_simulated": True}


def _parse_moment(value):
    moment = datetime.fromisoformat(str(value))
    if moment.tzinfo is None:
        raise ValueError("occurred_at must include a timezone")
    return moment


def _work_order_window(row):
    """解析档案里的「授权时段」形如 2026-03-10 08:00-10:00。"""
    window = row.get("授权时段") or ""
    try:
        day_part, hours = window.split(" ")
        start_s, end_s = hours.split("-")
        return day_part, start_s, end_s
    except ValueError:
        return None


def _within_window(row, moment):
    parsed = _work_order_window(row)
    if parsed is None:
        return False
    day_part, start_s, end_s = parsed
    if day_part != moment.date().isoformat():
        return False
    zone = moment.tzinfo
    start = datetime.fromisoformat("{}T{}:00".format(day_part, start_s)).replace(tzinfo=zone)
    end = datetime.fromisoformat("{}T{}:00".format(day_part, end_s)).replace(tzinfo=zone)
    return start <= moment <= end


# ---------------- 证据与规则 ----------------
def get_event_evidence(ctx, event_id):
    event = ctx.events.get(event_id)
    if event is None:
        return _not_found()
    evidence = {
        "asset_id": event["asset_id"],
        "source_uri": event["video_uri"],
        "start_ms": round(float(event["start_time"]) * 1000),
        "end_ms": round(float(event["end_time"]) * 1000),
        "time_base": event.get("time_base", "original_video"),
        "playback_url": config.playback_url(event),
    }
    facts = {
        "event_id": event["event_id"],
        "event_type": event.get("event_type"),
        "area_id": event.get("area_id"),
        "device_id": event.get("device_id"),
        "camera_id": event.get("camera_id"),
        "observations": event.get("observations", []),
        "graph": graph_records(event["event_id"]),
    }
    return _found(facts, [evidence])


def lookup_applicable_rule(ctx, event_type, area_id, occurred_at):
    moment = _parse_moment(occurred_at)
    if event_type != "walkway_violation":
        return _not_found()
    if area_id not in {row.get("area_id") for row in ctx.archive.devices()}:
        return _not_found()
    version = select_version(moment.date().isoformat(), ctx.releases.published())
    if version is None:
        return _not_found()
    sop = ctx.archive.sop(version["version"]) or {}
    clause = (sop.get("clauses") or {}).get("1") or {}
    facts = {
        "rule_version": version["version"],
        "clause_id": "第 1 条",
        "clause_title": clause.get("title"),
        "required_evidence": required_evidence(event_type, version["version"], area_id),
        "simulated": True,
    }
    evidence = [{"asset_id": sop.get("file"), "position": "第 1 条",
                 "version": version["version"]}]
    return _found(facts, evidence)


def get_work_order(ctx, device_id, area_id, occurred_at):
    moment = _parse_moment(occurred_at)
    device = ctx.archive.device(device_id)
    if device is None or device.get("area_id") != area_id:
        return _not_found()
    for row in ctx.archive.work_orders():
        if row.get("device_id") != device_id or not row.get("work_order_id"):
            continue
        if _within_window(row, moment):
            return _found({
                "work_order_id": row["work_order_id"],
                "state": "valid",
                "area_id": area_id,
                "device_id": device_id,
                "authorized_window": row.get("授权时段"),
                "job": row.get("作业类型"),
                "simulated": True,
            }, [{"asset_id": "工单记录", "record_id": row["work_order_id"]}])
    return _not_found()


def get_permit(ctx, work_order_id, area_id, occurred_at):
    moment = _parse_moment(occurred_at)
    day = moment.date().isoformat()
    for row in ctx.archive.permits_for(work_order_id):
        if row.get("area_id") != area_id:
            continue
        if row.get("state") != "valid":
            continue
        if row.get("valid_from", "9999") <= day <= row.get("valid_to", ""):
            return _found({
                "permit_id": row["permit_id"],
                "work_order_id": work_order_id,
                "area_id": area_id,
                "state": "valid",
                "valid_from": row.get("valid_from"),
                "valid_to": row.get("valid_to"),
                "simulated": True,
            }, [{"asset_id": "作业许可", "record_id": row["permit_id"]}])
    return _not_found()


def check_rule(ctx, day, area, job):
    published = ctx.releases.published()
    result = rule_summary(day, area, job, v3_published=published)
    if "error" in result:
        return {"status": "not_found", **result, "v3_published": published}
    result["v3_published"] = published
    result["notice"] = "模拟 SOP，上传不等于发布。v3 第4条仅适用于 AREA-A 检修。"
    return result


# ---------------- 会话与历史 ----------------
def get_session_observation(ctx, session_id):
    result = ctx.sessions.observation(session_id)
    session = result.get("session") or {}
    ctx.review.save_audit({"tool": "get_session_observation", "session_id": session_id,
                           "turn": session.get("turn")})
    return result


def trace_history(ctx, event_id):
    result = ctx.review.trace_history(event_id)
    result.setdefault("is_simulated", True)
    return result


# ---------------- 旧工具名兼容别名 ----------------
def get_session_observation_d6(ctx, session_id):
    record = ctx.sessions.live.get(session_id)
    result = record if record else {"status": "not_found"}
    ctx.review.save_audit({"tool": "get_session_observation_d6", "session_id": session_id,
                           "turn": result.get("turn")})
    return result


def get_session_observation_d4(ctx, session_id):
    observation = ctx.sessions.observation(session_id)
    session = observation.get("session") or {}
    if not session or observation.get("source") == "live":
        return {"status": "not_found", "facts": {}, "evidence": []}
    if session.get("status") == "review_required":
        return {"status": "review_required", "facts": session, "evidence": []}
    return {"status": "ok", "facts": session, "evidence": observation.get("evidence", [])}


def resolve_referent_d4(ctx, session_id):
    return ctx.sessions.referent(session_id)


def get_event_evidence_d3(ctx, event_id):
    return get_event_evidence(ctx, event_id)

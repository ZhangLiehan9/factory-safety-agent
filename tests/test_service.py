"""统一服务的接口回归：HTTP（研判/溯源/SOP 维护/播放）与 MCP 工具。"""
import json

import pytest
from fastapi.testclient import TestClient

from safety_agent.service.context import Context
from safety_agent.service.http_app import create_app

MCP_HEADERS = {"Accept": "application/json, text/event-stream"}


@pytest.fixture()
def client(tmp_path):
    app = create_app(Context(state_dir=str(tmp_path)))
    with TestClient(app, base_url="http://127.0.0.1:18080") as test_client:
        yield test_client


BASE = dict(event="EVT-0_te21-001", start=1, at=2, end=3, mode="text",
            source="replay", ms=4000)


def turn(client, **kwargs):
    payload = dict(BASE)
    payload.update(kwargs)
    return client.post("/api/turn", json=payload).raise_for_status().json()


def mcp_call(client, name, arguments):
    response = client.post("/mcp", headers=MCP_HEADERS, json={
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": name, "arguments": arguments}}).raise_for_status()
    result = response.json()["result"]
    return json.loads(result["content"][0]["text"])


# ---------------- 现场研判 ----------------
def test_two_turn_session_returns_card_and_frame(client):
    first = turn(client, text="为什么报警")
    assert first["turn"] == 1 and first["sid"]
    assert first["source"] == "replay"
    assert abs(first["original_ms"] - 4000) <= 100
    assert first["card"]["camera_id"] == "CAM-A01"
    assert first["rule"]["version"] == "v2.0"
    assert {"confirmed_crossing", "confirmed_crossing_duration"} <= set(first["missing"])
    frame = client.get("/api/frame/" + first["sid"])
    assert frame.status_code == 200 and frame.content.startswith(b"\xff\xd8")

    second = turn(client, sid=first["sid"], text="工单编号是 WO-20260310-01")
    assert second["turn"] == 2
    assert "event_time" in second["missing"]
    assert "confirmed_crossing" in second["missing"]


def test_missing_branches_and_request_validation(client):
    assert "order_check" in turn(client, text="WO-101")["missing"]
    assert "target" in turn(client, text="旁边那台")["missing"]
    gap = turn(client, event="EVT-0_te23-001", text="")
    assert {"speech", "clear_frame", "authorization_work_order"} <= set(gap["missing"])
    assert "工单" in gap["reply"]
    assert client.post("/api/turn", json=dict(BASE, text="x", at=7)).status_code == 422
    assert client.post("/api/turn", json=dict(BASE, text="x", event="EVT-NOPE")).status_code == 409
    first = turn(client, text="巡检")
    conflict = client.post("/api/turn", json=dict(BASE, sid=first["sid"],
                                                  event="EVT-0_te23-001", text="x"))
    assert conflict.status_code == 409


def test_camera_frame_is_flagged_for_target_confirmation(client):
    import base64

    import cv2
    import numpy as np

    image = np.full((120, 160, 3), 128, dtype=np.uint8)
    image[::7, :] = 200
    raw = cv2.imencode(".jpg", image)[1].tobytes()
    record = turn(client, text="为什么报警", source="camera", ms=0,
                  image=base64.b64encode(raw).decode())
    assert record["source"] == "camera"
    assert "verify_camera_target" in record["missing"]


# ---------------- 对话路由与溯源 ----------------
def test_ask_routes_and_history(client):
    first = client.post("/api/ask", json=dict(BASE, text="开始巡检")).raise_for_status().json()
    assert first["route"] == "巡检"
    follow = client.post("/api/ask", json=dict(
        BASE, sid=first["sid"], text="为什么报警")).raise_for_status().json()
    assert follow["route"] == "现场研判" or follow["route"] == "巡检"
    history = client.post("/api/ask", json=dict(
        BASE, sid=first["sid"], text="以前怎样整改")).raise_for_status().json()
    assert history["route"] == "历史溯源"
    ids = [item["id"] for item in history["history"]["items"]]
    assert ids == ["EVT-H01", "EVT-H04", "EVT-H03"]
    assert "模拟关联" in history["reply"]
    assert client.post("/api/ask", json=dict(BASE, text="以前怎样整改")).status_code == 409
    assert client.post("/api/ask", json=dict(BASE, event="EVT-NOPE", text="x")).status_code == 404


def test_case_endpoint(client):
    card = client.get("/api/case/EVT-0_te21-001").json()
    assert card["work_order_id"] == "WO-20260310-01"
    assert client.get("/api/case/EVT-NOPE").json() == {"status": "not_found"}


# ---------------- SOP 维护 ----------------
def test_sop_documents_and_review_flow(client):
    v2 = client.get("/api/sop/2")
    assert v2.status_code == 200 and "第 1 条" in v2.text
    assert client.get("/api/sop/v3.0").status_code == 200
    assert client.get("/api/sop/9").status_code == 404

    doc = client.get("/api/sop/3").text
    comparison = client.post("/api/review", json={"document": doc}).raise_for_status().json()
    assert comparison["concept"] == "作业许可"
    review = dict(document=doc, actor="模拟回归", reason="临时目录内审核")
    client.post("/api/review", json=dict(review, decision="拒绝")).raise_for_status()
    before = client.get("/api/versions").json()
    assert [item["version"] for item in before["regression"]] == ["v1.0", "v2.0", "v2.0"]
    assert before["regression"][-1]["check_permit"] is False

    client.post("/api/review", json=dict(review, decision="接受")).raise_for_status()
    after = client.get("/api/versions").json()
    assert [item["version"] for item in after["regression"]] == ["v1.0", "v2.0", "v3.0"]
    assert after["regression"][-1]["check_permit"] is True
    assert after["regression"][-1]["missing"] == ["作业许可及覆盖范围"]
    repeated = client.post("/api/review", json=dict(review, decision="接受"))
    assert repeated.status_code == 409
    invalid = client.post("/api/review", json={"document": doc, "decision": "接受",
                                               "actor": "", "reason": ""})
    assert invalid.status_code == 409


# ---------------- 播放与文件 ----------------
def test_play_page_and_range_requests(client):
    assert client.get("/").status_code == 200
    assert client.get("/play").status_code == 200
    video = client.get("/videos/test/0_safe_walkway_violation/0_te21.mp4",
                       headers={"Range": "bytes=0-99"})
    assert video.status_code == 206
    assert len(video.content) == 100
    assert video.headers["content-range"].startswith("bytes 0-99/")
    clip = client.get("/api/clip/0_te22", headers={"Range": "bytes=0-99"})
    assert clip.status_code == 206
    assert client.get("/api/clip/bad").status_code == 404
    assert client.get("/videos/../../README.md").status_code == 404


# ---------------- MCP ----------------
def test_mcp_tool_listing_and_legacy_aliases(client):
    response = client.post("/mcp", headers=MCP_HEADERS, json={
        "jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})
    tools = [tool["name"] for tool in response.json()["result"]["tools"]]
    for name in ("get_event_evidence", "lookup_applicable_rule", "get_work_order",
                 "get_permit", "get_session_observation", "trace_history", "check_rule"):
        assert name in tools
    for name in ("get_event_evidence_d3", "get_session_observation_d4",
                 "resolve_referent_d4", "get_session_observation_d6"):
        assert name in tools


def test_mcp_evidence_rules_and_orders(client):
    evidence = mcp_call(client, "get_event_evidence", {"event_id": "EVT-0_te21-001"})
    assert evidence["status"] == "ok" and evidence["is_simulated"] is True
    assert evidence["evidence"][0]["start_ms"] == 1000
    assert "/play?uri=" in evidence["evidence"][0]["playback_url"]
    assert mcp_call(client, "get_event_evidence", {"event_id": "EVT-NOPE"})["status"] == "not_found"

    old = mcp_call(client, "lookup_applicable_rule", {
        "event_type": "walkway_violation", "area_id": "AREA-A",
        "occurred_at": "2025-12-31T10:00:00+08:00"})
    new = mcp_call(client, "lookup_applicable_rule", {
        "event_type": "walkway_violation", "area_id": "AREA-A",
        "occurred_at": "2026-03-10T10:00:00+08:00"})
    assert old["facts"]["rule_version"] == "v1.0"
    assert new["facts"]["rule_version"] == "v2.0"
    assert mcp_call(client, "lookup_applicable_rule", {
        "event_type": "panel_opened", "area_id": "AREA-A",
        "occurred_at": "2026-03-10T10:00:00+08:00"})["status"] == "not_found"
    with pytest.raises(Exception):
        mcp_call(client, "lookup_applicable_rule", {
            "event_type": "walkway_violation", "area_id": "AREA-A",
            "occurred_at": "2026-03-10T10:00:00"})

    order = mcp_call(client, "get_work_order", {
        "device_id": "DEV-A01", "area_id": "AREA-A",
        "occurred_at": "2026-03-10T09:00:00+08:00"})
    assert order["facts"]["work_order_id"] == "WO-20260310-01"
    assert mcp_call(client, "get_work_order", {
        "device_id": "DEV-A02", "area_id": "AREA-A",
        "occurred_at": "2026-03-10T09:00:00+08:00"})["status"] == "not_found"


def test_mcp_permits_history_and_check_rule(client):
    permit = mcp_call(client, "get_permit", {
        "work_order_id": "WO-20260410-01", "area_id": "AREA-A",
        "occurred_at": "2026-04-10T09:00:00+08:00"})
    assert permit["facts"]["permit_id"] == "PERMIT-20260410-01"
    other_area = mcp_call(client, "get_permit", {
        "work_order_id": "WO-20260410-01", "area_id": "AREA-B",
        "occurred_at": "2026-04-10T11:00:00+08:00"})
    assert other_area["facts"]["permit_id"] == "PERMIT-20260401-02"
    assert mcp_call(client, "get_permit", {
        "work_order_id": "WO-20260410-01", "area_id": "AREA-A",
        "occurred_at": "2026-04-11T09:00:00+08:00"})["status"] == "not_found"
    assert mcp_call(client, "get_permit", {
        "work_order_id": "WO-20260310-01", "area_id": "AREA-A",
        "occurred_at": "2026-03-10T09:00:00+08:00"})["status"] == "not_found"

    history = mcp_call(client, "trace_history", {"event_id": "EVT-0_te21-001"})
    assert [item["id"] for item in history["items"]] == ["EVT-H01", "EVT-H04", "EVT-H03"]
    assert history["is_simulated"] is True

    rule = mcp_call(client, "check_rule", {"day": "2026-04-10", "area": "AREA-A", "job": "检修"})
    assert rule["version"] == "v2.0" and rule["check_permit"] is False
    assert rule["v3_published"] is False
    doc = client.get("/api/sop/3").text
    client.post("/api/review", json={"document": doc, "decision": "接受",
                                     "actor": "模拟回归", "reason": "临时目录内接受"}).raise_for_status()
    rule = mcp_call(client, "check_rule", {"day": "2026-04-10", "area": "AREA-A", "job": "检修"})
    assert rule["version"] == "v3.0" and rule["check_permit"] is True
    assert rule["v3_published"] is True
    no_permit = mcp_call(client, "check_rule", {"day": "2026-04-10", "area": "AREA-B", "job": "检修"})
    assert no_permit["check_permit"] is False
    assert mcp_call(client, "check_rule", {"day": "2024-01-01", "area": "AREA-A",
                                           "job": "检修"})["status"] == "not_found"


def test_mcp_session_observation_live_and_archived(client):
    first = turn(client, text="为什么报警")
    live = mcp_call(client, "get_session_observation", {"session_id": first["sid"]})
    assert live["status"] == "ok" and live["source"] == "live"
    assert live["session"]["turn"] == 1

    archived = mcp_call(client, "get_session_observation", {"session_id": "SITE-ACC-A01"})
    assert archived["status"] == "ok" and archived["source"] == "archive"
    assert archived["session"]["referent"]["device_id"] == "DEV-A01"
    assert archived["evidence"][0]["position"].endswith("-keyframe.jpg")

    missing = mcp_call(client, "get_session_observation", {"session_id": "SITE-MISSING-VIDEO"})
    assert missing["status"] == "review_required"
    assert mcp_call(client, "get_session_observation", {"session_id": "SITE-NOPE"})["status"] == "not_found"

    referent = mcp_call(client, "resolve_referent_d4", {"session_id": "SITE-ACC-A01"})
    assert referent["facts"]["device_id"] == "DEV-A01"
    legacy = mcp_call(client, "get_session_observation_d4", {"session_id": "SITE-ACC-A01"})
    assert legacy["status"] == "ok" and legacy["facts"]["session_id"] == "SITE-ACC-A01"
    legacy_live = mcp_call(client, "get_session_observation_d6", {"session_id": first["sid"]})
    assert legacy_live["turn"] == 1
    alias = mcp_call(client, "get_event_evidence_d3", {"event_id": "EVT-0_te21-001"})
    assert alias["status"] == "ok"

#!/usr/bin/env python3
"""MCP 协议级验收：按客户端顺序 initialize → tools/list → tools/call 走一遍。

用纯标准库驱动统一服务（``python -m safety_agent serve``）的 ``/mcp`` 端点，
核对工具契约、必填参数与事件/规则/工单/许可/历史查询的返回状态。即使没有平台
账号，也能证明「协议层是对得上的」。

用法:
    python evaluation/scenarios/mcp_protocol.py
"""
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
REPORTS = os.path.join(ROOT, "evaluation", "reports")
OUT_JSON = os.path.join(REPORTS, "mcp_protocol.json")

PRIMARY_TOOLS = {
    "get_event_evidence": ("event_id",),
    "lookup_applicable_rule": ("event_type", "area_id", "occurred_at"),
    "get_work_order": ("device_id", "area_id", "occurred_at"),
    "get_permit": ("work_order_id", "area_id", "occurred_at"),
    "get_session_observation": ("session_id",),
    "trace_history": ("event_id",),
    "check_rule": ("day", "area", "job"),
}
LEGACY_TOOLS = ("get_event_evidence_d3", "get_session_observation_d4",
                "resolve_referent_d4", "get_session_observation_d6")
HEADERS = {"Content-Type": "application/json",
           "Accept": "application/json, text/event-stream"}


def free_port():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def start_service(port):
    env = dict(os.environ)
    env["PYTHONPATH"] = os.path.join(ROOT, "src")
    env["PYTHONIOENCODING"] = "utf-8"
    process = subprocess.Popen(
        [sys.executable, "-m", "safety_agent", "serve",
         "--host", "127.0.0.1", "--port", str(port)],
        cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    deadline = time.time() + 30
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(
                    "http://127.0.0.1:{}/api/health".format(port), timeout=1) as response:
                if response.status == 200:
                    return process
        except Exception:
            time.sleep(0.3)
    process.terminate()
    raise RuntimeError("统一服务未能在 30 秒内就绪")


def rpc(url, method, params=None, timeout=15):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method,
                       "params": params or {}}).encode()
    request = urllib.request.Request(url, body, HEADERS)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        payload = json.loads(response.read())
    if "error" in payload:
        raise RuntimeError("{}: {}".format(payload["error"].get("code"),
                                           payload["error"].get("message")))
    return payload.get("result", {})


def call_tool(url, name, arguments):
    result = rpc(url, "tools/call", {"name": name, "arguments": arguments})
    return json.loads(result["content"][0]["text"])


def main(argv=None):
    port = free_port()
    server = start_service(port)
    url = "http://127.0.0.1:{}/mcp".format(port)
    checks = []
    try:
        init = rpc(url, "initialize", {
            "protocolVersion": "2025-06-18", "capabilities": {},
            "clientInfo": {"name": "protocol-check", "version": "1.0"}})
        checks.append({"check": "initialize", "ok":
                       bool(init.get("serverInfo", {}).get("name"))
                       and "tools" in (init.get("capabilities") or {}),
                       "detail": init.get("serverInfo")})

        tools = rpc(url, "tools/list", {})["tools"]
        names = [tool["name"] for tool in tools]
        by_name = {tool["name"]: tool for tool in tools}
        checks.append({"check": "tools/list 包含正式工具", "ok":
                       all(name in names for name in PRIMARY_TOOLS),
                       "detail": [n for n in names if n in PRIMARY_TOOLS]})
        checks.append({"check": "旧工具名保留兼容别名", "ok":
                       all(name in names for name in LEGACY_TOOLS),
                       "detail": [n for n in names if n in LEGACY_TOOLS]})
        required_ok = all(
            set(PRIMARY_TOOLS[name]) == set(by_name[name]["inputSchema"].get("required", []))
            for name in PRIMARY_TOOLS if name in by_name)
        checks.append({"check": "每个工具声明必填参数", "ok": required_ok,
                       "detail": {name: by_name[name]["inputSchema"].get("required")
                                  for name in PRIMARY_TOOLS if name in by_name}})

        evidence = call_tool(url, "get_event_evidence", {"event_id": "EVT-0_te21-001"})
        checks.append({"check": "事件证据 EVT-0_te21-001", "ok":
                       evidence.get("status") == "ok"
                       and evidence.get("facts", {}).get("event_id") == "EVT-0_te21-001"
                       and evidence.get("evidence", [{}])[0].get("asset_id") == "VID-SAFE-0_te21",
                       "detail": evidence.get("facts", {}).get("event_id")})

        old = call_tool(url, "lookup_applicable_rule", {
            "event_type": "walkway_violation", "area_id": "AREA-A",
            "occurred_at": "2025-12-31T10:00:00+08:00"})
        new = call_tool(url, "lookup_applicable_rule", {
            "event_type": "walkway_violation", "area_id": "AREA-A",
            "occurred_at": "2026-03-10T10:00:00+08:00"})
        v3 = call_tool(url, "lookup_applicable_rule", {
            "event_type": "walkway_violation", "area_id": "AREA-A",
            "occurred_at": "2026-04-10T10:00:00+08:00"})
        checks.append({"check": "规则版本边界 v1.0 / v2.0 / v3.0", "ok":
                       old.get("facts", {}).get("rule_version") == "v1.0"
                       and new.get("facts", {}).get("rule_version") == "v2.0"
                       and v3.get("facts", {}).get("rule_version") == "v3.0"
                       and "permit" in (v3.get("facts", {}).get("required_evidence") or []),
                       "detail": [old.get("facts", {}).get("rule_version"),
                                  new.get("facts", {}).get("rule_version"),
                                  v3.get("facts", {}).get("rule_version")]})

        order = call_tool(url, "get_work_order", {
            "device_id": "DEV-A01", "area_id": "AREA-A",
            "occurred_at": "2026-03-10T09:00:00+08:00"})
        checks.append({"check": "工单查询命中", "ok":
                       order.get("status") == "ok"
                       and order.get("facts", {}).get("work_order_id") == "WO-20260310-01",
                       "detail": order.get("facts", {}).get("work_order_id")})

        order_missing = call_tool(url, "get_work_order", {
            "device_id": "DEV-A02", "area_id": "AREA-A",
            "occurred_at": "2026-03-10T09:00:00+08:00"})
        checks.append({"check": "缺工单返回 not_found", "ok":
                       order_missing.get("status") == "not_found",
                       "detail": order_missing.get("status")})

        permit = call_tool(url, "get_permit", {
            "work_order_id": "WO-20260410-01", "area_id": "AREA-A",
            "occurred_at": "2026-04-10T09:00:00+08:00"})
        checks.append({"check": "许可查询命中", "ok":
                       permit.get("status") == "ok"
                       and permit.get("facts", {}).get("permit_id") == "PERMIT-20260410-01",
                       "detail": permit.get("facts", {}).get("permit_id")})

        permit_missing = call_tool(url, "get_permit", {
            "work_order_id": "WO-20260310-01", "area_id": "AREA-A",
            "occurred_at": "2026-03-10T09:00:00+08:00"})
        checks.append({"check": "缺许可返回 not_found", "ok":
                       permit_missing.get("status") == "not_found",
                       "detail": permit_missing.get("status")})

        history = call_tool(url, "trace_history", {"event_id": "EVT-0_te21-001"})
        history_ids = [item["id"] for item in history.get("items", [])]
        checks.append({"check": "历史溯源", "ok":
                       {"EVT-H01", "EVT-H03", "EVT-H04"} <= set(history_ids),
                       "detail": history_ids})

        rule = call_tool(url, "check_rule", {
            "day": "2026-04-10", "area": "AREA-A", "job": "检修"})
        checks.append({"check": "check_rule 返回 v3 且要求许可", "ok":
                       rule.get("version") == "v3.0" and rule.get("check_permit") is True
                       and rule.get("v3_published") is True,
                       "detail": {"version": rule.get("version"),
                                  "check_permit": rule.get("check_permit")}})
    finally:
        server.terminate()
        server.wait(timeout=15)

    failed = [item for item in checks if not item["ok"]]
    payload = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "protocol": "MCP streamable HTTP（JSON-RPC over HTTP POST）",
        "flow": ["initialize", "tools/list", "tools/call"],
        "checks": checks,
        "passed": not failed,
        "not_covered": ["Nexent 平台侧注册与智能体绑定与对话记录（需平台账号）"],
    }
    os.makedirs(REPORTS, exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)

    for item in checks:
        print("  [{}] {}".format("OK" if item["ok"] else "FAIL", item["check"]))
    print("\n协议级验收: {}".format("通过" if not failed else "未通过"))
    print("已写入 {}".format(os.path.relpath(OUT_JSON, ROOT)))
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""第 6 天：MCP 协议级验收（按 Nexent 客户端的调用顺序走一遍）。

Nexent 接入 MCP 的过程就是：initialize -> tools/list -> tools/call。本脚本用纯
标准库按这个顺序驱动 `src/nexent_handoff/d2/server.py`，核对工具契约、必填参数与
三个仿真用例的返回状态。这样即使没有平台账号，也能证明「协议层是对得上的」。

Nexent 平台侧的绑定与对话记录仍需在平台上完成（src/onsite_review/serve.py 依赖 mcp 包，
本机未安装，这里不覆盖）。

用法:
    python src/eval/protocol_acceptance.py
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
SRC = os.path.dirname(HERE)
ROOT = os.path.dirname(SRC)
OUT_JSON = os.path.join(HERE, "protocol_acceptance.json")
SERVER = os.path.join(SRC, "nexent_handoff", "d2", "server.py")
EXPECTED_TOOLS = {"get_event_evidence", "lookup_applicable_rule",
                  "get_work_order", "get_permit"}


def free_port():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def rpc(url, method, params=None, timeout=15):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method,
                       "params": params or {}}).encode()
    request = urllib.request.Request(url, body,
                                     {"Content-Type": "application/json"})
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
    server = subprocess.Popen(
        [sys.executable, SERVER, "--bind", "127.0.0.1", "--port", str(port)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    checks = []
    try:
        url = "http://127.0.0.1:{}/mcp".format(port)
        for _ in range(30):
            try:
                rpc(url, "ping")
                break
            except Exception:
                time.sleep(0.2)

        init = rpc(url, "initialize", {"protocolVersion": "2025-03-26"})
        tools = rpc(url, "tools/list").get("tools", [])
        names = {t["name"] for t in tools}
        required_ok = all(
            set(t.get("inputSchema", {}).get("required", [])) for t in tools)
        checks.append({"check": "initialize", "ok": bool(init.get("protocolVersion")),
                       "detail": init.get("protocolVersion")})
        checks.append({"check": "tools/list 四个工具", "ok": names == EXPECTED_TOOLS,
                       "detail": sorted(names)})
        checks.append({"check": "每个工具声明必填参数", "ok": required_ok,
                       "detail": {t["name"]: t["inputSchema"]["required"] for t in tools}})

        evidence = call_tool(url, "get_event_evidence", {"event_id": "D2-OLD-001"})
        checks.append({"check": "事件证据 D2-OLD-001", "ok": evidence.get("status") == "ok",
                       "detail": evidence.get("facts", {}).get("observation")})

        old_rule = call_tool(url, "lookup_applicable_rule", {
            "event_type": "walkway_violation", "area_id": "AREA-D2-DEMO",
            "occurred_at": "2026-11-23T10:00:00+08:00"})
        new_rule = call_tool(url, "lookup_applicable_rule", {
            "event_type": "walkway_violation", "area_id": "AREA-D2-DEMO",
            "occurred_at": "2026-11-24T10:00:00+08:00"})
        checks.append({"check": "规则版本边界", "ok":
                       old_rule.get("facts", {}).get("rule_version") == "v1"
                       and new_rule.get("facts", {}).get("rule_version") == "v2",
                       "detail": {"old": old_rule.get("facts"), "new": new_rule.get("facts")}})

        permit = call_tool(url, "get_permit", {
            "work_order_id": "WO-D2-MISSING", "area_id": "AREA-D2-DEMO",
            "occurred_at": "2026-11-24T11:00:00+08:00"})
        checks.append({"check": "缺许可返回 not_found", "ok": permit.get("status") == "not_found",
                       "detail": permit.get("status")})

        order = call_tool(url, "get_work_order", {
            "device_id": "DEVICE-D2-DEMO", "area_id": "AREA-D2-DEMO",
            "occurred_at": "2026-11-24T10:00:00+08:00"})
        checks.append({"check": "工单查询", "ok": order.get("status") == "ok",
                       "detail": order.get("facts", {}).get("work_order_id")})
    finally:
        server.terminate()
        server.wait(timeout=10)

    failed = [c for c in checks if not c["ok"]]
    payload = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "protocol": "MCP streamable HTTP（JSON-RPC over HTTP POST）",
        "flow": ["initialize", "tools/list", "tools/call"],
        "checks": checks,
        "passed": not failed,
        "not_covered": ["Nexent 平台侧注册与智能体绑定", "src/onsite_review/serve.py（需要 mcp 包）"],
    }
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    for check in checks:
        print("  [{}] {}".format("OK" if check["ok"] else "FAIL", check["check"]))
    print("\n协议级验收: {}".format("通过" if not failed else "未通过"))
    print("已写入 {}".format(os.path.relpath(OUT_JSON, ROOT)))
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())

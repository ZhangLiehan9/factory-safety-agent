#!/usr/bin/env python3
"""工具与服务失败分支：注入 7 类失败，核对下游分类正确、不编造结论。

要求：区分「没查到」「服务失败」，失败时保留失败状态、不给出确定结论。

    control_ok   真实服务正常返回           -> sufficient
    bad_params   真实服务传错参数           -> tool_failed / rpc_error
    unknown_tool 真实服务调用未知工具       -> tool_failed / rpc_error
    not_found    真实服务未收录的事件       -> not_found
    timeout      服务挂起 5s，客户端 1s     -> tool_failed / timeout
    http_500     服务返回 500               -> tool_failed / http_error
    bad_json     返回非 JSON 正文           -> tool_failed / bad_json
    reset        连接被直接断开             -> tool_failed / connection_reset

用法:
    python evaluation/scenarios/failure_branches.py
"""
import http.client
import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "src"))
REPORTS = os.path.join(ROOT, "evaluation", "reports")

OUT_JSON = os.path.join(REPORTS, "failure_branches.json")
CLIENT_TIMEOUT = 1.0
TOOL = "get_event_evidence"
ARGS = {"event_id": "EVT-0_te21-001"}
HEADERS = {"Content-Type": "application/json",
           "Accept": "application/json, text/event-stream"}


class Stub(BaseHTTPRequestHandler):
    mode = "ok"

    def log_message(self, *args):
        pass

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        self.rfile.read(length)
        if self.mode == "timeout":
            time.sleep(5)
            return
        if self.mode == "http_500":
            self.send_response(500)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if self.mode == "reset":
            self.close_connection = True
            try:
                self.connection.close()
            except OSError:
                pass
            return
        if self.mode == "bad_json":
            body = b"<html>upstream error</html>"
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_response(404)
        self.send_header("Content-Length", "0")
        self.end_headers()


def start_stub(mode):
    handler = type("Handler", (Stub,), {"mode": mode})
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, "http://127.0.0.1:{}/mcp".format(server.server_address[1])


def free_port():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def start_service(port):
    """启动统一服务（子进程），等待健康检查通过。"""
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


def call_tool(url, tool=TOOL, args=None, timeout=CLIENT_TIMEOUT):
    """调用 MCP tools，并归类为 sufficient / not_found / tool_failed。"""
    args = ARGS if args is None else args
    body = json.dumps({
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": tool, "arguments": args},
    }).encode()
    started = time.perf_counter()
    try:
        request = urllib.request.Request(url, body, HEADERS)
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:
        return _failed("http_error", "HTTP {}".format(exc.code), started)
    except urllib.error.URLError as exc:
        reason = str(exc.reason)
        low = reason.lower()
        if "timed out" in low:
            kind = "timeout"
        elif "refused" in low:
            kind = "connection_refused"
        else:
            kind = "connection_error"
        return _failed(kind, reason, started)
    except socket.timeout:
        return _failed("timeout", "socket timeout", started)
    except (ConnectionResetError, ConnectionRefusedError, http.client.RemoteDisconnected) as exc:
        return _failed("connection_reset", "{}: {}".format(type(exc).__name__, exc), started)

    try:
        payload = json.loads(raw)
    except ValueError:
        return _failed("bad_json", raw[:80].decode("utf-8", "replace"), started)

    if "error" in payload:
        return _failed("rpc_error",
                       "{}: {}".format(payload["error"].get("code"),
                                       payload["error"].get("message")), started)

    result = payload.get("result") or {}
    if result.get("isError"):
        return _failed("rpc_error", _text_of(result), started)
    try:
        value = json.loads(result["content"][0]["text"])
    except (KeyError, IndexError, ValueError):
        return _failed("bad_payload", "缺少 result.content[0].text", started)

    elapsed = round((time.perf_counter() - started) * 1000, 1)
    status = value.get("status", "unknown")
    if status == "not_found":
        return {"evidence_status": "not_found", "error": None,
                "detail": value, "elapsed_ms": elapsed}
    if status != "ok":
        return {"evidence_status": "tool_failed", "error": "unexpected_status",
                "detail": value, "elapsed_ms": elapsed}
    return {"evidence_status": "sufficient", "error": None,
            "detail": value, "elapsed_ms": elapsed}


def _text_of(result):
    try:
        return result["content"][0]["text"]
    except (KeyError, IndexError, TypeError):
        return str(result)[:120]


def _failed(kind, message, started):
    return {
        "evidence_status": "tool_failed",
        "error": kind,
        "detail": message,
        "elapsed_ms": round((time.perf_counter() - started) * 1000, 1),
    }


def decide(results):
    """下游研判：任一必需工具失败 -> 待核验，绝不输出结论。"""
    failed = [name for name, result in results.items()
              if result["evidence_status"] == "tool_failed"]
    missing = [name for name, result in results.items()
               if result["evidence_status"] == "not_found"]
    if failed:
        return {
            "status": "review_required",
            "decision": None,
            "missing": sorted(failed + missing),
            "reason": "tool_failed",
            "message": "取证工具不可用，保留已有证据并转人工复核",
        }
    if missing:
        return {
            "status": "review_required",
            "decision": None,
            "missing": sorted(missing),
            "reason": "not_found",
            "message": "未查到对应记录，不做推断",
        }
    return {"status": "ok", "decision": "candidate",
            "missing": [], "reason": None, "message": "证据齐备"}


def run():
    cases = []
    port = free_port()
    server = start_service(port)
    try:
        url = "http://127.0.0.1:{}/mcp".format(port)
        ok = call_tool(url)
        cases.append({"case": "control_ok", "url": url, "expect": "sufficient",
                      "result": ok, "decide": decide({TOOL: ok})})

        bad = call_tool(url, args={})  # 缺少必填参数 event_id
        cases.append({"case": "bad_params", "url": url,
                      "expect": "tool_failed", "expect_error": "rpc_error",
                      "result": bad, "decide": decide({TOOL: bad})})

        unknown = call_tool(url, tool="no_such_tool")
        cases.append({"case": "unknown_tool", "url": url,
                      "expect": "tool_failed", "expect_error": "rpc_error",
                      "result": unknown, "decide": decide({TOOL: unknown})})

        missing = call_tool(url, args={"event_id": "EVT-NOT-FOUND-001"})
        cases.append({"case": "not_found", "url": url,
                      "expect": "not_found", "result": missing,
                      "decide": decide({TOOL: missing})})
    finally:
        server.terminate()
        server.wait(timeout=15)

    for mode, expect_error in (("timeout", "timeout"), ("http_500", "http_error"),
                               ("bad_json", "bad_json"), ("reset", "connection_reset")):
        stub, url = start_stub(mode)
        try:
            result = call_tool(url)
        finally:
            stub.shutdown()
            stub.server_close()
        cases.append({"case": mode, "url": url, "expect": "tool_failed",
                      "expect_error": expect_error,
                      "result": result, "decide": decide({TOOL: result})})
    return cases


def check(cases):
    problems = []
    for case in cases:
        actual = case["result"]["evidence_status"]
        if actual != case["expect"]:
            problems.append((case["case"], case["expect"], actual,
                             case["result"].get("error")))
            continue
        if case["expect"] == "tool_failed":
            if not case["result"]["error"]:
                problems.append((case["case"], "有错误类型", "空", None))
            if case["decide"]["decision"] is not None:
                problems.append((case["case"], "不得给出结论", "给了结论", None))
            if case["decide"]["status"] != "review_required":
                problems.append((case["case"], "review_required", "其他", None))
        expected_error = case.get("expect_error")
        if expected_error and case["result"]["error"] != expected_error:
            problems.append((case["case"], expected_error,
                             case["result"]["error"], "错误分类不一致"))
    return problems


def main(argv=None):
    cases = run()
    problems = check(cases)

    payload = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "client_timeout_s": CLIENT_TIMEOUT,
        "cases": cases,
        "checks": {
            "passed": not problems,
            "problems": [
                {"case": case, "expected": expect, "actual": actual, "note": note}
                for case, expect, actual, note in problems
            ],
        },
    }
    os.makedirs(REPORTS, exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)

    print("\n{:<14} {:<16} {:<14} {:<22} {}".format(
        "用例", "证据状态", "下游状态", "错误类型", "耗时(ms)"))
    for case in cases:
        print("{:<14} {:<16} {:<14} {:<22} {}".format(
            case["case"], case["result"]["evidence_status"],
            case["decide"]["status"], case["result"].get("error") or "-",
            case["result"]["elapsed_ms"]))

    if problems:
        print("\n核对未通过:")
        for case, expect, actual, note in problems:
            print("  ! {} 期望 {} 实际 {}（{}）".format(case, expect, actual, note))
    else:
        print("\n核对通过：失败均归为 tool_failed，下游一律 review_required 且不给结论")
    print("已写入 {}".format(os.path.relpath(OUT_JSON, ROOT)))
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())

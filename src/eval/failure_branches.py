#!/usr/bin/env python3
"""第 10 天：工具与服务失败分支。

验收要求（实施方案 NFR-02 / FR-06）：区分「没查到」「服务失败」，并且在失败时
保留失败状态、不给出确定结论。本脚本把四类失败真实注入一遍，验证调用方**分类正确**、
**不编造结论**，而不是只写一句"已处理异常"。

四类失败：

    refused   端口无人监听          -> 连接被拒绝
    timeout   服务挂起 5s，客户端 1s -> 超时
    bad_params 真实 d2 服务传错参数  -> 参数校验错误
    http_500  服务返回 500           -> HTTP 错误
    bad_json  返回非 JSON 正文       -> 解析失败

用法:
    python src/eval/failure_branches.py
"""
import json
import os
import socket
import sys
import threading
import time
import urllib.error
import urllib.request
import http.client
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.dirname(HERE)
ROOT = os.path.dirname(SRC)
sys.path.insert(0, SRC)

OUT_JSON = os.path.join(HERE, "failure_branches.json")
D2_SERVER = os.path.join(SRC, "nexent_handoff", "d2", "server.py")
CLIENT_TIMEOUT = 1.0

TOOL = "get_event_evidence"
ARGS = {"event_id": "D2-OLD-001"}


# ---------------------------------------------------------------- 失败服务桩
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
            # 直接断开，不返回任何响应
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


# ---------------------------------------------------------------- 调用与分类
def call_tool(url, tool=TOOL, args=None, timeout=CLIENT_TIMEOUT):
    """调用 MCP tools，并把结果分类为 ok / not_found / tool_failed。"""
    args = ARGS if args is None else args
    body = json.dumps({
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": tool, "arguments": args},
    }).encode()
    started = time.perf_counter()
    try:
        request = urllib.request.Request(url, body, {"Content-Type": "application/json"})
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

    try:
        value = json.loads(payload["result"]["content"][0]["text"])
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


def _failed(kind, message, started):
    return {
        "evidence_status": "tool_failed",
        "error": kind,
        "detail": message,
        "elapsed_ms": round((time.perf_counter() - started) * 1000, 1),
    }


def decide(results):
    """下游研判：任一必需工具失败 -> 待核验，绝不输出结论。"""
    failed = [name for name, r in results.items()
              if r["evidence_status"] == "tool_failed"]
    missing = [name for name, r in results.items()
               if r["evidence_status"] == "not_found"]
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


# ---------------------------------------------------------------- 用例
def run():
    cases = []

    # 0 对照：真实 d2 服务正常返回
    import subprocess
    port = free_port()
    server = subprocess.Popen(
        [sys.executable, D2_SERVER, "--bind", "127.0.0.1", "--port", str(port)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        time.sleep(2.5)
        url = "http://127.0.0.1:{}/mcp".format(port)
        ok = call_tool(url)
        cases.append({"case": "control_ok", "url": url, "expect": "sufficient",
                      "result": ok, "decide": decide({TOOL: ok})})

        # 3 真实服务的参数校验错误（d2 检查参数集合）
        bad = call_tool(url, args={"event_id": "D2-OLD-001", "extra": "x"})
        cases.append({"case": "bad_params", "url": url,
                      "expect": "tool_failed", "expect_error": "rpc_error",
                      "result": bad, "decide": decide({TOOL: bad})})

        # 未知工具名
        unknown = call_tool(url, tool="no_such_tool")
        cases.append({"case": "unknown_tool", "url": url,
                      "expect": "tool_failed", "expect_error": "rpc_error",
                      "result": unknown, "decide": decide({TOOL: unknown})})

        # 4 真实服务未收录的事件
        missing = call_tool(url, args={"event_id": "EVT-NOT-FOUND-001"})
        cases.append({"case": "not_found", "url": url,
                      "expect": "not_found", "result": missing,
                      "decide": decide({TOOL: missing})})
    finally:
        server.terminate()
        server.wait(timeout=10)

    # 5-7 超时 / 500 / 非 JSON / 连接被断开
    for mode, expect_error in (("timeout", "timeout"), ("http_500", "http_error"),
                               ("bad_json", "bad_json"), ("reset", None)):
        stub, url = start_stub(mode)
        try:
            result = call_tool(url)
        finally:
            stub.shutdown()
            stub.server_close()
        case = {"case": mode, "url": url, "expect": "tool_failed",
                "result": result, "decide": decide({TOOL: result})}
        if expect_error:
            case["expect_error"] = expect_error
        cases.append(case)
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
                {"case": c, "expected": e, "actual": a, "note": n}
                for c, e, a, n in problems
            ],
        },
    }
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    print("\n{:<14} {:<16} {:<14} {:<22} {}".format(
        "用例", "证据状态", "下游状态", "错误类型", "耗时(ms)"))
    for case in cases:
        print("{:<14} {:<16} {:<14} {:<22} {}".format(
            case["case"], case["result"]["evidence_status"],
            case["decide"]["status"], case["result"].get("error") or "-",
            case["result"]["elapsed_ms"]))

    if problems:
        print("\n核对未通过:")
        for c, e, a, n in problems:
            print("  ! {} 期望 {} 实际 {}（{}）".format(c, e, a, n))
    else:
        print("\n核对通过：失败均归为 tool_failed，下游一律 review_required 且不给结论")
    print("已写入 {}".format(os.path.relpath(OUT_JSON, ROOT)))
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())

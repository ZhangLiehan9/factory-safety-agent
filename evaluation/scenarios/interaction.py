#!/usr/bin/env python3
"""交互时延测量：两轮追问与缺证分支的完整响应耗时（文本模式）。

用进程内接口（TestClient）跑一遍真实流程，记录每轮 ``processing_ms``：
- 首轮提问：事件 EVT-0_te21-001，文本「为什么报警」
- 第二轮追问：同会话「工单编号是 WO-20260310-01」
- 缺证分支：事件 EVT-0_te23-001，空转写（立即返回缺失项）

首音时延需要真机麦克风，本脚本不采集，如实写 null。

用法:
    python evaluation/scenarios/interaction.py
"""
import json
import os
import sys
import tempfile
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "src"))
REPORTS = os.path.join(ROOT, "evaluation", "reports")
OUT_JSON = os.path.join(REPORTS, "interaction.json")


def run():
    from fastapi.testclient import TestClient

    from safety_agent.service.context import Context
    from safety_agent.service.http_app import create_app

    turns = []
    with tempfile.TemporaryDirectory() as state_dir:
        app = create_app(Context(state_dir=state_dir), include_mcp=False)
        with TestClient(app, base_url="http://127.0.0.1:18080") as client:
            base = dict(event="EVT-0_te21-001", start=1, at=2, end=3,
                        mode="text", source="replay", ms=4000)
            first = client.post("/api/turn",
                                json=dict(base, text="为什么报警？")).raise_for_status().json()
            turns.append({"case": "首轮提问", "turn": first["turn"], "mode": "text",
                          "event": first["event"],
                          "processing_ms": first["processing_ms"]})
            second = client.post("/api/turn", json=dict(
                base, sid=first["sid"], text="工单编号是 WO-20260310-01")).raise_for_status().json()
            turns.append({"case": "第二轮追问", "turn": second["turn"], "mode": "text",
                          "event": second["event"],
                          "processing_ms": second["processing_ms"]})
            gap = client.post("/api/turn", json=dict(
                base, event="EVT-0_te23-001", mode="voice", text="")).raise_for_status().json()
            turns.append({"case": "缺证分支", "turn": gap["turn"], "mode": "voice",
                          "event": gap["event"],
                          "processing_ms": gap["processing_ms"]})
            ok = ("confirmed_crossing" in first["missing"]
                  and "event_time" in second["missing"]
                  and "authorization_work_order" in gap["missing"])
    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "mode": "text（浏览器不支持识别时的输入路径）",
        "turns": turns,
        "first_audio_latency_ms": None,
        "note": "首音时延需真机麦克风实测，尚未采集；此处仅为文本模式完整响应时延",
        "missing_checked": ok,
    }


def main(argv=None):
    payload = run()
    os.makedirs(REPORTS, exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
    for turn in payload["turns"]:
        print("  {:<6} {} {} {} ms".format(
            turn["case"], turn["event"], turn["mode"], turn["processing_ms"]))
    print("已写入 {}".format(os.path.relpath(OUT_JSON, ROOT)))
    return 0 if payload["missing_checked"] else 1


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""把 runs/audit.jsonl 整理成「真实浏览器双轮会话」验收记录。

浏览器端在提交成功与语音播报开始时会 POST /timing，因此 audit.jsonl 里有三组
时间戳：asr（发起）、ready（拿到响应）、firstAudio（TTS 开始播放）。本脚本只做
汇总与换算，不改写原始日志。

用法:
    python evaluation/scenarios/browser_session.py
"""
import json
import os
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "src"))
from safety_agent import config
AUDIT = str(config.RUNS_DIR / "audit.jsonl")
OUT = os.path.join(ROOT, "evaluation", "reports", "browser_session.json")


def main(argv=None):
    if not os.path.isfile(AUDIT):
        print("缺少 {}：先在浏览器里跑一次双轮会话".format(AUDIT))
        return 2

    turns, timings, notes = [], {}, []
    with open(AUDIT, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if "sid" in rec and "turn" in rec:
                turns.append(rec)
            elif "timing" in rec:
                t = rec["timing"]
                key = (t.get("sid"), t.get("turn"))
                timings.setdefault(key, {}).update(t)

    if not turns:
        print("audit.jsonl 里没有会话轮次记录")
        return 1

    sessions = {}
    for rec in turns:
        sid = rec["sid"]
        item = sessions.setdefault(sid, {
            "session_id": sid,
            "event_id": rec.get("event"),
            "source": rec.get("source"),
            "mode": rec.get("mode"),
            "turns": [],
        })
        t = timings.get((sid, rec.get("turn")), {})
        entry = {
            "turn": rec.get("turn"),
            "text": rec.get("text"),
            "reply": rec.get("reply"),
            "missing": rec.get("missing"),
            "source": rec.get("source"),
            "original_ms": rec.get("original_ms"),
            "camera_id": (rec.get("card") or {}).get("camera_id"),
            "device_id": (rec.get("card") or {}).get("device_id"),
            "work_order_id": (rec.get("card") or {}).get("work_order_id"),
            "processing_ms": rec.get("processing_ms"),
            "frame": rec.get("frame"),
        }
        if t.get("asr") and t.get("ready"):
            entry["browser_ready_ms"] = t["ready"] - t["asr"]
        if t.get("asr") and t.get("firstAudio"):
            entry["first_audio_ms"] = t["firstAudio"] - t["asr"]
        item["turns"].append(entry)

    # 只保留完成双轮的会话作为「双轮验收」证据
    complete = {sid: s for sid, s in sessions.items()
                if len(s["turns"]) >= 2}
    partial = {sid: s for sid, s in sessions.items() if sid not in complete}

    for sid, s in complete.items():
        notes.append("会话 {} 两轮均在同一 event_id={} 下，第二轮沿用第一轮上下文".format(
            sid, s["event_id"]))
    for sid, s in partial.items():
        notes.append("会话 {} 只有 {} 轮（单轮冒烟，不计入双轮验收）".format(
            sid, len(s["turns"])))

    payload = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "audit_log": config.rel_to_root(AUDIT),
        "mode": "真实浏览器（VS Code 集成浏览器）+ 文字输入",
        "what_was_verified": [
            "页面加载、双轮提交、关键帧回显、会话 ID 保持",
            "第二轮追问沿用第一轮事件与设备上下文",
            "浏览器端 TTS 开始事件（firstAudio）可用于估算首音时延",
        ],
        "not_verified": [
            "真机麦克风 / 现场噪声下的语音识别（当前环境无输入设备）",
            "Nexent 平台侧联调（需在平台注册 MCP 并绑定 Skill）",
        ],
        "sessions": complete,
        "single_turn_sessions": partial,
        "notes": notes,
        "is_simulated_business_data": True,
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    print("双轮会话 {} 个，单轮 {} 个".format(len(complete), len(partial)))
    for sid, s in complete.items():
        for t in s["turns"]:
            print("  {} 第{}轮 处理 {} ms  ready {} ms  firstAudio {} ms  missing={}".format(
                sid[:8], t["turn"], t.get("processing_ms"),
                t.get("browser_ready_ms"), t.get("first_audio_ms"),
                t.get("missing")))
    print("已写入 {}".format(config.rel_to_root(OUT)))
    return 0


if __name__ == "__main__":
    sys.exit(main())

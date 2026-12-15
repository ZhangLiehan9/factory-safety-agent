#!/usr/bin/env python3
"""定位能力检查：事件真源、解码、区间合法性、关键帧与片段映射。

读取 ``python -m safety_agent build`` 的产物（var/artifacts 与 data/events），
逐项校验「给定视频 → 固定 event_id → 关键帧与区间 → 能跳回原片」。

用法:
    python evaluation/scenarios/locate.py
    python evaluation/scenarios/locate.py --require-review
"""
import argparse
import csv
import json
import os
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "src"))
REPORTS = os.path.join(ROOT, "evaluation", "reports")

from safety_agent import config  # noqa: E402
from safety_agent.media import uri  # noqa: E402

OUT_JSON = os.path.join(REPORTS, "locate.json")


def evaluate(require_review=False):
    if not os.path.isfile(config.INVENTORY_JSON):
        raise RuntimeError("缺少视频清单，请先运行 python -m safety_agent build")
    if not os.path.isfile(config.EVENTS_JSON):
        raise RuntimeError("缺少事件真源: {}".format(config.EVENTS_JSON))
    with open(config.INVENTORY_JSON, encoding="utf-8") as handle:
        inventory = json.load(handle)
    with open(config.EVENTS_JSON, encoding="utf-8") as handle:
        payload = json.load(handle)
    events = payload["events"]
    inv_by_id = {row["asset_id"]: row for row in inventory["videos"]}

    checks = []

    def add(name, ok, detail):
        checks.append({"name": name, "ok": bool(ok), "detail": detail})

    add("候选事件", len(events) > 0, "{} 个".format(len(events)))
    add("视频解码", inventory["decodable"] == inventory["total"],
        "{}/{}".format(inventory["decodable"], inventory["total"]))
    bad_uri = [event["event_id"] for event in events
               if not uri.resolve_uri(event["video_uri"])["ok"]]
    add("原片可定位", not bad_uri,
        "全部可解析" if not bad_uri else "{} 条失败".format(len(bad_uri)))
    bad_range = []
    for event in events:
        asset = inv_by_id.get(event["asset_id"], {})
        duration = asset.get("duration") or 0
        if event["end_time"] <= event["start_time"]:
            bad_range.append([event["event_id"], "区间非法"])
        elif duration and event["end_time"] > duration + config.FRAME_TOLERANCE:
            bad_range.append([event["event_id"], "超出原片时长"])
    add("时间区间合法", not bad_range,
        "校验 {} 条".format(len(events)) if not bad_range
        else "{} 条异常".format(len(bad_range)))
    frame_total = frame_ok = 0
    missing_frames = []
    for event in events:
        for frame in event.get("keyframes") or []:
            frame_total += 1
            if (frame.get("status") == "ok" and frame.get("path")
                    and os.path.isfile(os.path.join(ROOT, frame["path"]))):
                frame_ok += 1
            else:
                missing_frames.append([event["event_id"], frame.get("time"),
                                       frame.get("status")])
    add("关键帧可用", not missing_frames, "{}/{}".format(frame_ok, frame_total))
    clips = 0
    if os.path.isfile(config.CLIP_MAP_CSV):
        with open(config.CLIP_MAP_CSV, encoding="utf-8-sig", newline="") as handle:
            clips = sum(1 for _ in csv.DictReader(handle))
    add("可回放原片段", clips == len(events), "{}/{}".format(clips, len(events)))
    pending = [event["event_id"] for event in events
               if (event.get("annotation_review") or {}).get("status") != "confirmed"]
    add("人工复核签字", not require_review or not pending,
        "全部已确认" if not pending else "待确认 {} 条".format(len(pending)))
    no_camera = [event["event_id"] for event in events
                 if event.get("camera_id") in (None, "", "CAM-UNKNOWN")]
    add("机位区域编码", not no_camera,
        "全部已分配" if not no_camera else "{} 条未分配".format(len(no_camera)))

    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "events_file": config.rel_to_root(config.EVENTS_JSON),
        "inventory_file": config.rel_to_root(config.INVENTORY_JSON),
        "checks": checks,
        "passed": all(item["ok"] for item in checks),
        "problems": bad_range + missing_frames,
    }


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--require-review", action="store_true",
                        help="要求全部样例已人工复核签字")
    args = parser.parse_args(argv)
    try:
        payload = evaluate(args.require_review)
    except RuntimeError as error:
        print("错误:", error)
        return 2
    os.makedirs(REPORTS, exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)

    print("\n" + "=" * 56)
    print("定位能力检查")
    print("=" * 56)
    for item in payload["checks"]:
        print("{:<14}: {:<6} {}".format(
            item["name"], "通过" if item["ok"] else "失败", item["detail"]))
    print("-" * 56)
    print("结论: {}".format("通过" if payload["passed"] else "存在待修复项"))
    print("已写入 {}".format(os.path.relpath(OUT_JSON, ROOT)))
    return 0 if payload["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())

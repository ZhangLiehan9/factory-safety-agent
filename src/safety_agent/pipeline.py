"""构建流水线：视频清单 → 候选事件 → 关键帧与回放片段映射。

产物位置：
- ``var/artifacts/video_inventory.json|.csv``（清单）
- ``data/events/events.json``（事件唯一真源，冻结入库）
- ``var/frames/``、``var/clips/``、``var/artifacts/mappings/clip_map.csv``
"""
from __future__ import annotations

import csv

from . import config
from .events import build as events_build
from .media import inventory, play, uri

CLIP_MAP_FIELDS = [
    "clip_id", "clip_path", "event_id", "asset_id", "video_uri",
    "start_time", "end_time", "offset_from_original", "duration",
    "clip_duration_actual", "duration_error", "codec", "backend", "created_at",
]


def export_clips(events, inventory_map, created_at=None):
    """逐个事件导出片段并校验偏移，生成原片↔片段映射表。"""
    config.CLIP_DIR.mkdir(parents=True, exist_ok=True)
    config.CLIP_MAP_CSV.parent.mkdir(parents=True, exist_ok=True)
    rows, problems = [], []
    for event in events:
        asset = inventory_map.get(event["asset_id"])
        summary = play.summarize(event, asset)
        clip = play.export_clip(event, asset)
        if not summary["original_video"]["resolved"]:
            problems.append((event["event_id"], "原片 URI 无法解析"))
        if not clip.get("ok"):
            problems.append((event["event_id"], "片段导出失败: {}".format(clip.get("error"))))
            continue
        if clip["duration_error"] > 0.5:
            problems.append((event["event_id"],
                             "片段时长偏差 {:.3f}s".format(clip["duration_error"])))
        rows.append({
            "clip_id": "CLIP-{}-001".format(event["original_sample_id"]),
            "clip_path": clip["clip_path"],
            "event_id": event["event_id"],
            "asset_id": event["asset_id"],
            "video_uri": event["video_uri"],
            "start_time": event["start_time"],
            "end_time": event["end_time"],
            "offset_from_original": event["offset_from_original"],
            "duration": round(event["end_time"] - event["start_time"], 3),
            "clip_duration_actual": clip.get("clip_duration_actual"),
            "duration_error": clip.get("duration_error"),
            "codec": clip.get("codec"),
            "backend": clip.get("backend"),
            "created_at": created_at,
        })
    with open(config.CLIP_MAP_CSV, "w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CLIP_MAP_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    return rows, problems


def build(root=None, splits=None, limit=None, do_sha256=False):
    """执行完整构建；返回清单、事件、片段与问题清单。"""
    root = str(root or config.DATASET_ROOT)
    splits = list(splits or config.SPLITS)
    ok, message = uri.check_root(root)
    if not ok:
        raise RuntimeError(message)
    config.ensure_runtime_dirs()

    inv_payload = inventory.build_inventory(root, splits, do_sha256=do_sha256, limit=limit)
    inventory.write_outputs(inv_payload)
    inventory_map = {row["asset_id"]: row for row in inv_payload["videos"]}

    samples = events_build.load_samples()
    if samples is None:
        raise RuntimeError("缺少标注样例: {}".format(config.SAMPLES_CSV))
    events, problems = events_build.build_from_samples(inventory_map, samples)
    payload = events_build.write_events(events, {
        "mode": "samples",
        "samples_source": config.rel_to_root(config.SAMPLES_CSV),
    })
    rows, clip_problems = export_clips(events, inventory_map, payload.get("generated_at"))

    print("视频清单: {}/{} 可解码（{} 条降级）-> {}".format(
        inv_payload["decodable"], inv_payload["total"], inv_payload["degraded"],
        config.rel_to_root(config.INVENTORY_JSON)))
    print("事件真源: {} 个 -> {}".format(len(events), config.rel_to_root(config.EVENTS_JSON)))
    print("片段映射: {} 条 -> {}".format(len(rows), config.rel_to_root(config.CLIP_MAP_CSV)))
    for asset_id, message in problems + clip_problems:
        print("  ! {} {}".format(asset_id, message))
    return {
        "inventory": inv_payload,
        "events": events,
        "problems": problems,
        "clips": rows,
        "clip_problems": clip_problems,
    }

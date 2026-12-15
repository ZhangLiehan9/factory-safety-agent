#!/usr/bin/env python3
"""按 evaluation/manifest.csv 计算并输出音视频侧指标。

原则：**只报告真正测得到的量**。当前尚未接入检测模型，事件区间来自人工标注，
因此「召回率 / 误报率」无法给出有意义的数值，脚本会明确标注
``detector_not_connected`` 而不是拿标签自身循环论证出一个 1.0。

| 指标 | 口径 |
|---|---|
| 解码成功率 | inventory 中 decodable / total |
| URI 可解析率 | events 的 video_uri 能解析到真实文件的比例 |
| 主案例事件产出 | manifest(main_case) 中有对应事件的比例 |
| 感知集事件产出 | manifest(perception) 中有对应事件的比例（当前应为 0，如实反映） |
| 抽帧时间误差 | 关键帧 actual_time 与请求 time 的绝对差，p50 / max |
| 片段偏移误差 | 片段实际时长与区间时长的差，p50 / max |
| 回放导出时延 | 每个事件导出片段 + 抽关键帧的墙钟耗时，p50 / max |
| 交互时延 | evaluation/reports/interaction.json 的 processing_ms；首音时延未测 |
| 资源 | 测试设备、CPU 线程、峰值 RSS、是否使用 GPU |

用法:
    python evaluation/metrics.py                  # 计算并写 evaluation/reports/metrics.json + METRICS.md
    python evaluation/metrics.py --no-replay      # 跳过回放时延测量（更快）
"""
import argparse
import csv
import json
import os
import platform
import statistics
import sys
import time
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "src"))

from safety_agent import config  # noqa: E402
from safety_agent.media import decode, play, uri  # noqa: E402
from safety_agent.media.extract import load_inventory  # noqa: E402

REPORTS = os.path.join(HERE, "reports")
MANIFEST = os.path.join(HERE, "manifest.csv")
METRICS_JSON = os.path.join(REPORTS, "metrics.json")
METRICS_MD = os.path.join(REPORTS, "METRICS.md")
INTERACTION = os.path.join(REPORTS, "interaction.json")


def load_manifest():
    with open(MANIFEST, encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def load_events():
    with open(config.EVENTS_JSON, encoding="utf-8") as handle:
        return json.load(handle)["events"]


def percentile(values, q):
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    pos = (len(ordered) - 1) * q
    low = int(pos)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (pos - low)


def summarize(values, digits=3):
    if not values:
        return {"n": 0, "p50": None, "max": None, "mean": None}
    return {
        "n": len(values),
        "p50": round(percentile(values, 0.5), digits),
        "max": round(max(values), digits),
        "mean": round(statistics.fmean(values), digits),
    }


def peak_rss_mb():
    try:
        import psutil
        return round(psutil.Process().memory_info().peak_wset / (1 << 20), 1)
    except (ImportError, AttributeError):
        return None


def environment():
    import cv2
    return {
        "os": "{} {}".format(platform.system(), platform.release()),
        "cpu": platform.processor() or "unknown",
        "cpu_threads": os.cpu_count(),
        "python": platform.python_version(),
        "opencv": cv2.__version__,
        "ffmpeg_available": decode.have_ffmpeg(),
        "ffprobe_available": decode.have_ffprobe(),
        "gpu_used": False,
        "dataset_root": str(config.DATASET_ROOT),
        "measured_at": datetime.now().isoformat(timespec="seconds"),
    }


def measure_keyframe_error(events):
    offsets, status = [], {}
    for event in events:
        for frame in event.get("keyframes") or []:
            status[frame.get("status")] = status.get(frame.get("status"), 0) + 1
            if frame.get("actual_time") is None:
                continue
            offsets.append(abs(frame["actual_time"] - frame["time"]) * 1000.0)
    return offsets, status


def measure_clip_error():
    errors, rows = [], []
    if not os.path.isfile(config.CLIP_MAP_CSV):
        return errors, rows
    with open(config.CLIP_MAP_CSV, encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            rows.append(row)
            if row.get("duration_error"):
                errors.append(float(row["duration_error"]))
    return errors, rows


def measure_replay_latency(events, inventory):
    latencies = []
    for event in events:
        asset = inventory.get(event["asset_id"])
        if asset is None:
            continue
        start = time.perf_counter()
        play.export_clip(event, asset)
        latencies.append((time.perf_counter() - start) * 1000.0)
    return latencies


def interaction_latency():
    if not os.path.isfile(INTERACTION):
        return {"source": None, "turns": [],
                "note": "缺少 evaluation/reports/interaction.json；先运行 evaluation/scenarios/interaction.py",
                "first_audio_latency_ms": None}
    with open(INTERACTION, encoding="utf-8") as handle:
        data = json.load(handle)
    return {
        "source": "evaluation/reports/interaction.json",
        "mode": data.get("mode"),
        "turns": data.get("turns", []),
        "first_audio_latency_ms": data.get("first_audio_latency_ms"),
        "note": data.get("note") or "文本模式完整响应时延；首音时延需真机麦克风实测",
    }


def coverage(manifest, events, purpose):
    rows = [row for row in manifest if row["purpose"] == purpose]
    asset_events = {event["asset_id"]: event for event in events}
    covered = [row["asset_id"] for row in rows if row["asset_id"] in asset_events]
    missing = [row["asset_id"] for row in rows if row["asset_id"] not in asset_events]
    event_id_matches = sum(
        1 for row in rows
        if asset_events.get(row["asset_id"])
        and row["event_id"]
        and asset_events[row["asset_id"]]["event_id"] == row["event_id"])
    return {
        "purpose": purpose,
        "total": len(rows),
        "covered": len(covered),
        "missing": missing,
        "event_id_matches": event_id_matches,
    }


def compute(with_replay=True):
    manifest = load_manifest()
    events = load_events()
    inventory = load_inventory()

    with open(config.INVENTORY_JSON, encoding="utf-8") as handle:
        inv = json.load(handle)

    uri_ok = sum(1 for event in events if uri.resolve_uri(event["video_uri"])["ok"])
    kf_offsets, kf_status = measure_keyframe_error(events)
    clip_errors, clip_rows = measure_clip_error()
    offset_mismatch = [
        row for row in clip_rows
        if abs(float(row["offset_from_original"]) - float(row["start_time"])) > 1e-3
    ]
    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "manifest": {
            "path": config.rel_to_root(MANIFEST),
            "total": len(manifest),
            "main_case": sum(1 for row in manifest if row["purpose"] == "main_case"),
            "perception": sum(1 for row in manifest if row["purpose"] == "perception"),
        },
        "environment": environment(),
        "video": {
            "total": inv["total"],
            "decodable": inv["decodable"],
            "decode_success_rate": round(inv["decodable"] / inv["total"], 4) if inv["total"] else None,
            "has_audio": sum(1 for row in inv["videos"] if row["has_audio"]),
        },
        "event": {
            "total": len(events),
            "uri_resolvable": uri_ok,
            "uri_resolvable_rate": round(uri_ok / len(events), 4) if events else None,
            "evidence_status": {
                state: sum(1 for event in events if event["evidence_status"] == state)
                for state in sorted({event["evidence_status"] for event in events})
            },
        },
        "coverage": [
            coverage(manifest, events, "main_case"),
            coverage(manifest, events, "perception"),
        ],
        "localization": {
            "keyframe_time_error_ms": summarize(kf_offsets),
            "keyframe_status": kf_status,
            "clip_duration_error_s": summarize(clip_errors, digits=4),
            "clip_count": len(clip_rows),
            "offset_from_original_mismatch": len(offset_mismatch),
        },
        "replay_latency_ms": summarize(
            measure_replay_latency(events, inventory) if with_replay else [], digits=1),
        "interaction": interaction_latency(),
        "recall": {
            "value": None,
            "reason": "detector_not_connected",
            "note": "事件区间来自人工标注，用标签计算召回等于循环论证；接入检测后重算",
        },
        "false_alarm": {
            "value": None,
            "reason": "detector_not_connected",
            "note": "同理：当前 event_type 直接取自目录标签，误报率无意义",
        },
        "resources": {
            "gpu": "未使用（纯 CPU）",
            "peak_rss_mb": peak_rss_mb(),
        },
    }


def render_markdown(result):
    env = result["environment"]
    lines = [
        "# 音视频侧指标（自动生成）",
        "",
        "由 `python evaluation/metrics.py` 生成；口径见 [docs/evaluation.md](../../docs/evaluation.md)。",
        "**召回率与误报率当前未测**：检测模型尚未接入，事件区间来自人工标注。",
        "",
        "## 测试环境",
        "",
        "| 项 | 值 |",
        "|---|---|",
        "| 操作系统 | {} |".format(env["os"]),
        "| CPU | {} / {} 线程 |".format(env["cpu"], env["cpu_threads"]),
        "| GPU | {} |".format(env["gpu_used"] and "使用" or "未使用"),
        "| Python / OpenCV | {} / {} |".format(env["python"], env["opencv"]),
        "| ffmpeg / ffprobe | {} / {} |".format(
            "可用" if env["ffmpeg_available"] else "不可用",
            "可用" if env["ffprobe_available"] else "不可用"),
        "| 峰值 RSS | {} MB |".format(result["resources"]["peak_rss_mb"]),
        "| 测量时间 | {} |".format(result["generated_at"]),
        "",
        "## 清单",
        "",
        "| 用途 | 条数 | 有无事件 |",
        "|---|---|---|",
    ]
    for item in result["coverage"]:
        lines.append("| {} | {} | {}/{} |".format(
            item["purpose"], item["total"], item["covered"], item["total"]))
    lines += [
        "",
        "`main_case` 为主案例（有区间与复核签字）；`perception` 为感知评测集",
        "（只有目录标签，尚无事件，计入召回分母前必须先产出事件）。",
        "",
        "## 视频与事件",
        "",
        "| 指标 | 值 |",
        "|---|---|",
        "| 解码成功率 | {}/{}（{}%） |".format(
            result["video"]["decodable"], result["video"]["total"],
            round(100 * (result["video"]["decode_success_rate"] or 0), 2)),
        "| 事件 URI 可解析 | {}/{} |".format(
            result["event"]["uri_resolvable"], result["event"]["total"]),
        "| 事件条数 | {} |".format(result["event"]["total"]),
        "| 证据状态分布 | {} |".format(
            ", ".join("{} {}".format(k, v)
                      for k, v in result["event"]["evidence_status"].items())),
        "",
        "## 定位精度",
        "",
        "| 指标 | n | p50 | max | 均值 |",
        "|---|---|---|---|---|",
    ]
    kf = result["localization"]["keyframe_time_error_ms"]
    lines.append("| 关键帧时间误差 (ms) | {} | {} | {} | {} |".format(
        kf["n"], kf["p50"], kf["max"], kf["mean"]))
    clip = result["localization"]["clip_duration_error_s"]
    lines.append("| 片段时长误差 (s) | {} | {} | {} | {} |".format(
        clip["n"], clip["p50"], clip["max"], clip["mean"]))
    lines += [
        "",
        "关键帧状态：{}；片段偏移与 `start_time` 不一致：{} 条。".format(
            ", ".join("{} {}".format(k, v)
                      for k, v in result["localization"]["keyframe_status"].items()),
            result["localization"]["offset_from_original_mismatch"]),
        "",
        "> 事件区间尚无独立 ground truth（人工标注即基准），因此定位误差用",
        "> 「抽帧时间误差」与「片段时长误差」衡量，二者均为可独立核验的量。",
        "",
        "## 时延",
        "",
        "| 指标 | n | p50 | max | 均值 |",
        "|---|---|---|---|---|",
    ]
    replay = result["replay_latency_ms"]
    lines.append("| 事件回放导出 (ms) | {} | {} | {} | {} |".format(
        replay["n"], replay["p50"], replay["max"], replay["mean"]))
    interaction = result["interaction"]
    lines += ["", "交互时延（{}）：".format(interaction.get("source") or "无"),
              "", "| 场景 | 事件 | 模式 | 完整响应 (ms) |", "|---|---|---|---|"]
    for turn in interaction.get("turns", []):
        lines.append("| {} | {} | {} | {} |".format(
            turn["case"], turn["event"], turn["mode"], turn["processing_ms"]))
    lines += ["", "首音时延：**未测**（{}）。".format(interaction.get("note")), ""]
    fast = [turn for turn in interaction.get("turns", [])
            if turn["case"] == "缺证分支" and turn["processing_ms"] is not None
            and turn["processing_ms"] < 10]
    if fast:
        lines += [
            "> 「缺证分支」为 {:.2f} ms：该会话未绑定视频，服务立即返回缺少项，".format(
                fast[0]["processing_ms"]),
            "> 不代表完整研判耗时，仅说明缺证时不会等待超时。",
        ]
    lines += [
        "",
        "## 未测指标",
        "",
        "| 指标 | 原因 | 何时可测 |",
        "|---|---|---|",
        "| 事件召回率 | {} | 接入检测模型后 |".format(result["recall"]["reason"]),
        "| 误报率 | {} | 接入检测模型后 |".format(result["false_alarm"]["reason"]),
        "| 首音时延 | 需真机麦克风 | 现场自采复测时 |",
        "",
    ]
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-replay", action="store_true", help="跳过回放时延测量")
    args = parser.parse_args(argv)

    if not os.path.isfile(MANIFEST):
        print("缺少清单，请先运行 python evaluation/build_manifest.py")
        return 2
    if not os.path.isfile(config.INVENTORY_JSON):
        print("缺少视频清单，请先运行 python -m safety_agent build")
        return 2

    result = compute(with_replay=not args.no_replay)
    os.makedirs(REPORTS, exist_ok=True)
    with open(METRICS_JSON, "w", encoding="utf-8") as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2)
    with open(METRICS_MD, "w", encoding="utf-8") as handle:
        handle.write(render_markdown(result))

    video = result["video"]
    print("解码 {}/{}  事件 {}/{} 可解析".format(
        video["decodable"], video["total"],
        result["event"]["uri_resolvable"], result["event"]["total"]))
    for item in result["coverage"]:
        print("覆盖 {:<11} {}/{}".format(item["purpose"], item["covered"], item["total"]))
    kf = result["localization"]["keyframe_time_error_ms"]
    clip = result["localization"]["clip_duration_error_s"]
    print("关键帧时间误差 p50={}ms max={}ms | 片段时长误差 p50={}s max={}s".format(
        kf["p50"], kf["max"], clip["p50"], clip["max"]))
    replay = result["replay_latency_ms"]
    print("回放导出 p50={}ms max={}ms（n={}）".format(
        replay["p50"], replay["max"], replay["n"]))
    print("已写入 {} 与 {}".format(
        config.rel_to_root(METRICS_JSON), config.rel_to_root(METRICS_MD)))
    return 0


if __name__ == "__main__":
    sys.exit(main())

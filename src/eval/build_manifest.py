#!/usr/bin/env python3
"""生成统一的评测清单 src/eval/manifest.csv。

本仓库原本存在两套互不相干的评测清单：

- `src/video_pipeline/samples.csv`：主案例 6 条（有区间、有角色、有人工复核签字）
- `src/history_trace/evaluation-lock.json`：感知评测集 12 条（只有 asset 与 sha256，无区间）

D12 统计召回率时两套分母会给出不同数字。本脚本把两者合并成一份清单，用
`purpose` 列区分用途，指标分别计算、分别报告：

    purpose=main_case    主案例：有区间与复核签字，用于事件产出、定位与回放
    purpose=perception   感知评测集：只有目录标签，用于召回/误报（当前尚无事件）

用法:
    python src/eval/build_manifest.py            # 生成并校验
    python src/eval/build_manifest.py --check    # 只校验，不覆盖
"""
import argparse
import csv
import hashlib
import json
import os
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.dirname(HERE)
ROOT = os.path.dirname(SRC)
sys.path.insert(0, SRC)

from video_pipeline import config  # noqa: E402

MANIFEST = os.path.join(HERE, "manifest.csv")
SAMPLES = config.SAMPLES_CSV
LOCK = os.path.join(SRC, "history_trace", "evaluation-lock.json")

FIELDS = [
    "purpose", "asset_id", "split", "label_dir", "event_id", "role",
    "start_time", "end_time", "label", "expected_event_type",
    "sha256", "source",
]

LABEL_BY_DIR = {
    "0_safe_walkway_violation": ("unsafe", "walkway_violation"),
    "4_safe_walkway": ("safe", "walkway_normal"),
}


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def video_path(split, label_dir, sample_id):
    return os.path.join(config.DATASET_ROOT, split, label_dir, sample_id + ".mp4")


def rows_from_samples():
    """主案例：来自 samples.csv，含区间、角色与复核状态。"""
    rows = []
    with open(SAMPLES, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            if not r.get("asset_id"):
                continue
            sample_id = r["asset_id"].replace("VID-SAFE-", "")
            label_dir = r["label_dir"]
            label, event_type = LABEL_BY_DIR.get(label_dir, ("unknown", "unknown"))
            rows.append({
                "purpose": "main_case",
                "asset_id": r["asset_id"],
                "split": r["split"],
                "label_dir": label_dir,
                "event_id": "EVT-{}-001".format(sample_id),
                "role": r["sample_role"],
                "start_time": r["start_time"],
                "end_time": r["end_time"],
                "label": label,
                "expected_event_type": event_type,
                "sha256": "",
                "source": "src/video_pipeline/samples.csv",
            })
    return rows


def rows_from_lock():
    """感知评测集：来自 src/history_trace/evaluation-lock.json，按目录标签反推 role。"""
    if not os.path.isfile(LOCK):
        return []
    with open(LOCK, encoding="utf-8") as f:
        locked = json.load(f)
    rows = []
    for item in locked:
        sample_id = item["asset"]
        label_dir = "0_safe_walkway_violation" if sample_id.startswith("0_") else "4_safe_walkway"
        label, event_type = LABEL_BY_DIR.get(label_dir, ("unknown", "unknown"))
        rows.append({
            "purpose": "perception",
            "asset_id": "VID-SAFE-{}".format(sample_id),
            "split": "test",
            "label_dir": label_dir,
            "event_id": "",
            "role": "positive" if label == "unsafe" else "similar_negative",
            "start_time": "",
            "end_time": "",
            "label": label,
            "expected_event_type": event_type,
            "sha256": item["sha256"],
            "source": "src/history_trace/evaluation-lock.json",
        })
    return rows


def build():
    rows = rows_from_samples() + rows_from_lock()
    problems = []
    for row in rows:
        path = video_path(row["split"], row["label_dir"],
                          row["asset_id"].replace("VID-SAFE-", ""))
        if not os.path.isfile(path):
            problems.append((row["asset_id"], "文件不存在: {}".format(path)))
            continue
        digest = sha256_file(path)
        if row["sha256"] and row["sha256"] != digest:
            problems.append((row["asset_id"],
                             "sha256 不一致（清单 {} / 实测 {}）".format(
                                 row["sha256"][:12], digest[:12])))
        row["sha256"] = digest

    seen = {}
    for row in rows:
        if row["asset_id"] in seen:
            problems.append((row["asset_id"], "重复登记"))
        seen[row["asset_id"]] = row
    return rows, problems


def write(rows):
    with open(MANIFEST, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for row in rows:
            w.writerow(row)


def load():
    with open(MANIFEST, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="只校验已有清单，不重新生成")
    args = ap.parse_args(argv)

    if args.check:
        if not os.path.isfile(MANIFEST):
            print("清单不存在: {}，请先不带 --check 运行一次".format(MANIFEST))
            return 2
        rows = load()
        problems = []
        for row in rows:
            path = video_path(row["split"], row["label_dir"],
                              row["asset_id"].replace("VID-SAFE-", ""))
            if not os.path.isfile(path):
                problems.append((row["asset_id"], "文件不存在"))
            elif sha256_file(path) != row["sha256"]:
                problems.append((row["asset_id"], "sha256 与清单不一致"))
        print("清单 {} 条，校验异常 {} 条".format(len(rows), len(problems)))
        for asset_id, msg in problems:
            print("  ! {} {}".format(asset_id, msg))
        if problems:
            print("\n数据集与清单已不一致：重新运行 build_manifest.py 前先确认变更是预期的")
        return 0 if not problems else 1

    rows, problems = build()
    write(rows)
    by_purpose = {}
    for row in rows:
        by_purpose[row["purpose"]] = by_purpose.get(row["purpose"], 0) + 1

    print("已写入 {}（共 {} 条）".format(MANIFEST, len(rows)))
    for purpose, n in sorted(by_purpose.items()):
        print("  {:<12} {}".format(purpose, n))
    print("  main_case 事件 ID: {}".format(
        ", ".join(r["event_id"] for r in rows if r["purpose"] == "main_case")))
    if problems:
        print("\n校验问题 {} 条:".format(len(problems)))
        for asset_id, msg in problems:
            print("  ! {} {}".format(asset_id, msg))
        return 1
    print("\nsha256 全部核对通过，生成时间 {}".format(
        datetime.now().isoformat(timespec="seconds")))
    return 0


if __name__ == "__main__":
    sys.exit(main())

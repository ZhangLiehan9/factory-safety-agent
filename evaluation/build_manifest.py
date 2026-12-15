#!/usr/bin/env python3
"""生成统一的评测清单 evaluation/manifest.csv。

本仓库存在两套评测样本：

- ``data/annotations/samples.csv``：主案例 6 条（有区间、有角色、有人工复核签字）
- ``data/annotations/evaluation-lock.json``：感知评测集 12 条（只有 asset 与 sha256，无区间）

两套分母含义不同，不能混在一起统计。本脚本合并为一份清单，用 ``purpose`` 列区分：
分别计算、分别报告：

    purpose=main_case    主案例：有区间与复核签字，用于事件产出、定位与回放
    purpose=perception   感知评测集：只有目录标签，用于召回/误报（当前尚无事件）

用法:
    python evaluation/build_manifest.py            # 生成并校验
    python evaluation/build_manifest.py --check    # 只校验，不覆盖
"""
import argparse
import csv
import hashlib
import json
import os
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "src"))

from safety_agent import config  # noqa: E402

MANIFEST = os.path.join(HERE, "manifest.csv")
SAMPLES = str(config.SAMPLES_CSV)
LOCK = str(config.EVALUATION_LOCK)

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
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def video_path(split, label_dir, sample_id):
    return os.path.join(str(config.DATASET_ROOT), split, label_dir, sample_id + ".mp4")


def rows_from_samples():
    """主案例：来自 samples.csv，含区间、角色与复核状态。"""
    rows = []
    with open(SAMPLES, encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            if not row.get("asset_id"):
                continue
            sample_id = row["asset_id"].replace("VID-SAFE-", "")
            label, event_type = LABEL_BY_DIR.get(row["label_dir"], ("unknown", "unknown"))
            rows.append({
                "purpose": "main_case",
                "asset_id": row["asset_id"],
                "split": row["split"],
                "label_dir": row["label_dir"],
                "event_id": "EVT-{}-001".format(sample_id),
                "role": row["sample_role"],
                "start_time": row["start_time"],
                "end_time": row["end_time"],
                "label": label,
                "expected_event_type": event_type,
                "sha256": "",
                "source": "data/annotations/samples.csv",
            })
    return rows


def rows_from_lock():
    """感知评测集：来自 evaluation-lock.json，按目录标签反推 role。"""
    if not os.path.isfile(LOCK):
        return []
    with open(LOCK, encoding="utf-8") as handle:
        locked = json.load(handle)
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
            "source": "data/annotations/evaluation-lock.json",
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
            problems.append((row["asset_id"], "sha256 不一致（清单 {} / 实测 {}）".format(
                row["sha256"][:12], digest[:12])))
        row["sha256"] = digest
    seen = {}
    for row in rows:
        if row["asset_id"] in seen:
            problems.append((row["asset_id"], "重复登记"))
        seen[row["asset_id"]] = row
    return rows, problems


def write(rows):
    with open(MANIFEST, "w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def load():
    with open(MANIFEST, encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def check_existing():
    rows = load()
    problems = []
    for row in rows:
        path = video_path(row["split"], row["label_dir"],
                          row["asset_id"].replace("VID-SAFE-", ""))
        if not os.path.isfile(path):
            problems.append((row["asset_id"], "文件不存在"))
        elif sha256_file(path) != row["sha256"]:
            problems.append((row["asset_id"], "sha256 与清单不一致"))
    return rows, problems


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="只校验已有清单，不重新生成")
    args = parser.parse_args(argv)

    if args.check:
        if not os.path.isfile(MANIFEST):
            print("清单不存在: {}，请先不带 --check 运行一次".format(MANIFEST))
            return 2
        rows, problems = check_existing()
        print("清单 {} 条，校验异常 {} 条".format(len(rows), len(problems)))
        for asset_id, message in problems:
            print("  ! {} {}".format(asset_id, message))
        if problems:
            print("\n数据集与清单已不一致：重新运行 build_manifest.py 前先确认变更是预期的")
        return 0 if not problems else 1

    rows, problems = build()
    write(rows)
    by_purpose = {}
    for row in rows:
        by_purpose[row["purpose"]] = by_purpose.get(row["purpose"], 0) + 1
    print("已写入 {}（共 {} 条）".format(MANIFEST, len(rows)))
    for purpose, count in sorted(by_purpose.items()):
        print("  {:<12} {}".format(purpose, count))
    if problems:
        print("\n校验问题 {} 条:".format(len(problems)))
        for asset_id, message in problems:
            print("  ! {} {}".format(asset_id, message))
        return 1
    print("\nsha256 全部核对通过，生成时间 {}".format(
        datetime.now().isoformat(timespec="seconds")))
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""规则版本对照：同一原片不同时长区间对照 SOP v1/v2/v3。

规则按**事发日期**选版本，因此「新旧对照」不能只换日期——那样视频内容完全相同，
看不出差别。真正能区分 v1 与 v2 的是**越界持续时长**：

    通道类 SOP v1.0（2025-01-01 生效）：确认越界即告警
    通道类 SOP v2.0（2026-01-01 生效）：越界需持续超过 5 秒才告警
    检修许可 v3.0（2026-04-01 生效）：AREA-A 检修另需核对作业许可与覆盖区域

所以本脚本用同一原片的两段**不同时长**区间做对照：

    short  3.0 s  -> v1 告警 / v2 不告警（未达 5 秒）
    long   7.5 s  -> v1 告警 / v2 告警

v3 的差异体现在业务记录而非画面，用 `safety_agent.rules.rule_summary` 验证
「是否要求作业许可」。两者都实跑规则引擎，不手填结论。

用法:
    python evaluation/scenarios/rule_versions.py
"""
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
from safety_agent.archive import Archive, Releases  # noqa: E402
from safety_agent.media import decode  # noqa: E402
from safety_agent.media.extract import asset_video_path, load_inventory  # noqa: E402
from safety_agent.rules import assess_channel, channel_rule, rule_summary  # noqa: E402

OUT_CSV = os.path.join(REPORTS, "rule_version_cases.csv")
OUT_JSON = os.path.join(REPORTS, "rule_version_cases.json")
CLIP_DIR = os.path.join(str(config.CLIP_DIR), "rule_versions")

# 模拟事发日：分别落在 v1 / v2 / v3 生效区间内
DATES = {
    "v1": "2025-12-31",
    "v2": "2026-03-10",
    "v3": "2026-04-10",
}

# 对照区间：同一原片，时长 3.0s vs 7.5s，用于触发 v2 的时长条件
RANGES = {
    "short": (1.0, 4.0),
    "long": (1.0, 8.5),
}

CASES = [
    {"case_id": "RV-01", "asset": "VID-SAFE-0_te21", "range": "short",
     "crossing": True,
     "expect": "确认越界 3.0s：v1 告警 / v2 未达 5 秒不告警"},
    {"case_id": "RV-02", "asset": "VID-SAFE-0_te21", "range": "long",
     "crossing": True,
     "expect": "确认越界 7.5s：v1 与 v2 均告警"},
    {"case_id": "RV-03", "asset": "VID-SAFE-4_te5", "range": "long",
     "crossing": False,
     "expect": "安全反例：未确认越界，三个版本均不告警"},
]

# 版本作用域：v1/v2 是通道类 SOP（决定告警门槛），v3 是检修许可条款
VERSION_SCOPE = {
    "v1": "通道 SOP v1.0（2025-01-01）：确认越界即告警",
    "v2": "通道 SOP v2.0（2026-01-01）：越界需持续 >5 秒",
    "v3": "检修许可 v3.0（2026-04-01）：AREA-A 检修另需作业许可；通道门槛仍按 v2",
}


def rule_for(day):
    """返回通道规则适用版本（v1.0 / v2.0）。"""
    return channel_rule(day)


def verdict(day, seconds, crossing):
    """用真实规则引擎判定：crossing 表示是否已确认越界。"""
    return assess_channel(day, crossing=crossing, seconds=seconds)


def business_rule(day):
    """调用规则引擎，返回是否要求作业许可（v3 已发布时 AREA-A 检修要求许可）。"""
    try:
        archive = Archive()
        published = Releases(archive).published()
        return rule_summary(day, "AREA-A", "检修", v3_published=published)
    except Exception as exc:  # 档案或发布记录缺失时如实返回
        return {"error": "{}: {}".format(type(exc).__name__, exc)}


def export_clip(asset, start, end, name):
    path = asset_video_path(asset)
    os.makedirs(CLIP_DIR, exist_ok=True)
    out = os.path.join(CLIP_DIR, "{}.mp4".format(name))
    result = decode.extract_clip(path, start, end, out, asset.get("effective_fps"))
    return result, out


def run():
    inventory = load_inventory()
    rows = []
    for case in CASES:
        asset = inventory.get(case["asset"])
        if asset is None:
            print("  ! 清单中没有 {}".format(case["asset"]))
            continue
        start, end = RANGES[case["range"]]
        seconds = round(end - start, 3)

        clip_result, clip_path = export_clip(
            asset, start, end,
            "{}-{}".format(case["asset"].replace("VID-SAFE-", ""), case["range"]))
        clip_rel = config.rel_to_root(clip_path) if clip_result["ok"] else None

        for version, day in DATES.items():
            rule = rule_for(day)
            result = verdict(day, seconds, case["crossing"])
            business = business_rule(day)
            rows.append({
                "case_id": case["case_id"],
                "asset_id": case["asset"],
                "range": case["range"],
                "start_time": start,
                "end_time": end,
                "duration_s": seconds,
                "crossing": case["crossing"],
                "simulated_date": day,
                "expected_version": version,
                "version_scope": VERSION_SCOPE[version],
                "applied_version": (rule or {}).get("version") if rule else None,
                "decision": result["decision"],
                "missing": ";".join(result["missing"]),
                "requires_permit": business.get("check_permit"),
                "permit_missing": ";".join(business.get("missing") or []),
                "clip_path": clip_rel,
                "expect_note": case["expect"],
            })
            print("  {} {:<6} {} crossing={} {}s -> {} {:<15} permit={}".format(
                case["case_id"], case["range"], day, case["crossing"], seconds,
                (rule or {}).get("version"), result["decision"],
                business.get("check_permit")))
    return rows


def check(rows):
    """核对「新旧版本分别命中」，而不是只看脚本跑完。"""
    problems = []
    by_case = {}
    for row in rows:
        by_case.setdefault((row["case_id"], row["applied_version"]), []).append(row)

    def decision(case_id, version):
        hit = by_case.get((case_id, version))
        return hit[0]["decision"] if hit else None

    checks = [
        ("RV-01", "v1.0", "alert", "确认越界 3s 在 v1 下应告警"),
        ("RV-01", "v2.0", "no_alert", "确认越界 3s 在 v2 下未达 5s，应不告警"),
        ("RV-02", "v1.0", "alert", "确认越界 7.5s 在 v1 下应告警"),
        ("RV-02", "v2.0", "alert", "确认越界 7.5s 在 v2 下超过 5s，应告警"),
        ("RV-03", "v1.0", "no_alert", "未确认越界，v1 下不应告警"),
        ("RV-03", "v2.0", "no_alert", "未确认越界，v2 下不应告警"),
    ]
    for case_id, version, expected, note in checks:
        actual = decision(case_id, version)
        if actual != expected:
            problems.append((case_id, version, expected, actual, note))

    v3_rows = [r for r in rows if r["expected_version"] == "v3"]
    if not v3_rows:
        problems.append(("v3", "-", "存在 v3 用例", "无", "缺少 v3 日期"))
    else:
        if not any(r["requires_permit"] for r in v3_rows):
            problems.append(("v3", "permit", "要求作业许可", "未要求",
                             "v3 生效后 AREA-A 检修应要求许可"))
    v1_rows = [r for r in rows if r["expected_version"] == "v1"]
    if any(r["requires_permit"] for r in v1_rows):
        problems.append(("v1", "permit", "不要求许可", "要求了",
                         "v3 生效前不应要求许可"))
    return problems


def main(argv=None):
    rows = run()
    problems = check(rows)

    fields = ["case_id", "asset_id", "range", "start_time", "end_time",
              "duration_s", "crossing", "simulated_date", "expected_version",
              "version_scope", "applied_version", "decision", "missing",
              "requires_permit", "permit_missing", "clip_path", "expect_note"]
    with open(OUT_CSV, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)

    payload = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "note": "同一原片用不同时长区间对照 v1/v2 的持续时长条件；"
                "v3 的差异在业务记录（作业许可），不在画面",
        "dates": DATES,
        "ranges": RANGES,
        "cases": rows,
        "checks": {
            "passed": not problems,
            "problems": [
                {"case_id": c, "version": v, "expected": e, "actual": a,
                 "note": n} for c, v, e, a, n in problems
            ],
        },
        "is_simulated_dates": True,
    }
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    print("\n对照表: {}".format(config.rel_to_root(OUT_CSV)))
    if problems:
        print("核对未通过:")
        for c, v, e, a, n in problems:
            print("  ! {} {} 期望 {} 实际 {}（{}）".format(c, v, e, a, n))
    else:
        print("核对通过：v1/v2 由时长区分，v3 另要求作业许可")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())

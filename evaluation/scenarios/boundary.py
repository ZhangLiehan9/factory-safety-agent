#!/usr/bin/env python3
"""边界样例：遮挡 / 光照 / 噪声。

两件事分开做，避免把「合成素材」当成「真实异常」：

1. **筛查真实数据**：对 test 划分的通道类片段逐条测量亮度、对比度、纹理与噪声，
   输出分布与候选，供人工确认。没有检测模型，全部指标都是画面统计量。
2. **受控退化**：从一条真实片段派生遮挡、欠曝、过曝、噪声四组变体，用于验证
   「证据不足」分支是否真的会被触发。派生文件写入 `is_synthetic_degradation=true`，
   只用来测分支，不用于任何检出率统计。

用法:
    python evaluation/scenarios/boundary.py              # 筛查 + 生成退化变体 + 联系表
    python evaluation/scenarios/boundary.py --screen-only
"""
import argparse
import csv
import json
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "src"))
REPORTS = os.path.join(ROOT, "evaluation", "reports")

from safety_agent import config  # noqa: E402
from safety_agent.media import decode  # noqa: E402

OUT_CSV = os.path.join(REPORTS, "boundary_cases.csv")
OUT_JSON = os.path.join(REPORTS, "boundary_cases.json")
DEGRADED_DIR = str(config.DEGRADED_DIR)
SHEET_DIR = str(config.REVIEW_DIR)

LABEL_DIRS = ("0_safe_walkway_violation", "4_safe_walkway")
SPLIT = "test"
SAMPLE_STEP = 10

# 判定阈值。亮度/对比度/遮挡用绝对值（物理意义明确）；
# 噪声用相对阈值（语料中位数 + 4×MAD），因为不同压缩的底色噪声水平差异大。
THRESHOLDS = {
    "dark_luma": 45.0,
    "blowout_luma": 205.0,
    "low_contrast_std": 22.0,
    "occlusion_ratio": 0.30,
    "noise_mad_k": 4.0,
    "noise_floor": 8.0,
}


def _frames(path, step=SAMPLE_STEP):
    """顺序解码一次、每 step 帧取一帧。

    实测本机按帧号跳读单帧比顺序解码慢数倍（容器索引不可靠），因此顺序读。
    """
    import cv2
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        cap.release()
        return
    try:
        idx = 0
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            if idx % step == 0:
                yield frame
            idx += 1
    finally:
        cap.release()


def measure(path):
    """单条片段的画面统计量。全部为纯 CV 量，不含模型推断。"""
    import cv2
    import numpy as np

    lumas, stds, black, blow, tex = [], [], [], [], []
    hf_flat, jitter = [], []
    occlusion = []
    prev = None
    for frame in _frames(path):
        small = cv2.resize(frame, (320, 180), interpolation=cv2.INTER_AREA)
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY).astype(np.float32)
        lumas.append(float(gray.mean()))
        stds.append(float(gray.std()))
        black.append(float((gray < 30).mean()))
        blow.append(float((gray > 235).mean()))

        lap = cv2.Laplacian(gray, cv2.CV_32F, ksize=3)
        tex.append(float(lap.var()))
        # 平坦区域的噪声：梯度极小的像素上，拉普拉斯残差即为高频成分
        grad = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3) ** 2 + \
            cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3) ** 2
        flat = grad < np.percentile(grad, 40)
        if flat.any():
            hf_flat.append(float(np.abs(lap)[flat].mean()))

        # 遮挡代理：低纹理大块区域占比（镜头被挡、贴脸、大面积平整遮挡物）
        blur = cv2.blur(np.abs(lap), (21, 21))
        occlusion.append(float((blur < 1.5).mean()))

        if prev is not None:
            jitter.append(float(np.abs(gray - prev).mean()))
        prev = gray

    if not lumas:
        return None
    return {
        "luma_mean": round(statistics.fmean(lumas), 2),
        "luma_std": round(statistics.fmean(stds), 2),
        "black_ratio": round(statistics.fmean(black), 4),
        "blowout_ratio": round(statistics.fmean(blow), 4),
        "texture": round(statistics.fmean(tex), 2),
        "hf_flat": round(statistics.fmean(hf_flat), 3) if hf_flat else None,
        "temporal_jitter": round(statistics.fmean(jitter), 3) if jitter else None,
        "occlusion_ratio": round(statistics.fmean(occlusion), 4),
        "frames": len(lumas),
    }


def noise_threshold(values):
    """噪声阈值取语料中位数 + 4×MAD（无异常值假设），下限 noise_floor。"""
    if not values:
        return THRESHOLDS["noise_floor"]
    median = statistics.median(values)
    mad = statistics.median([abs(v - median) for v in values]) or 0.0
    return max(THRESHOLDS["noise_floor"], median + THRESHOLDS["noise_mad_k"] * mad)


def classify(m, noise_thr=None):
    """按阈值给出候选标签与理由；可能为空（说明该片段在这些维度上都正常）。"""
    reasons = []
    if m["luma_mean"] < THRESHOLDS["dark_luma"]:
        reasons.append("lighting_dark")
    if m["luma_mean"] > THRESHOLDS["blowout_luma"] or \
            m["blowout_ratio"] > 0.35:
        reasons.append("lighting_blowout")
    if m["luma_std"] < THRESHOLDS["low_contrast_std"]:
        reasons.append("low_contrast")
    if m["occlusion_ratio"] > THRESHOLDS["occlusion_ratio"]:
        reasons.append("occlusion")
    if noise_thr is not None and m["hf_flat"] is not None and \
            m["hf_flat"] > noise_thr:
        reasons.append("noise")
    return reasons


def screen():
    """先测全部片段，再按语料分布定噪声阈值，最后分类。"""
    raw = []
    for label_dir in LABEL_DIRS:
        directory = os.path.join(config.DATASET_ROOT, SPLIT, label_dir)
        if not os.path.isdir(directory):
            continue
        for fn in sorted(os.listdir(directory)):
            if not fn.lower().endswith(".mp4"):
                continue
            path = os.path.join(directory, fn)
            metrics = measure(path)
            if metrics is None:
                continue
            raw.append((os.path.splitext(fn)[0], label_dir, os.path.join(directory, fn), metrics))
            print("  measured", raw[-1][0], flush=True)

    noise_thr = noise_threshold([m["hf_flat"] for _, _, _, m in raw if m["hf_flat"] is not None])
    print("  噪声阈值 = {:.2f}（中位数 + 4×MAD）".format(noise_thr))

    rows = []
    for sample_id, label_dir, _path, metrics in raw:
        rows.append({
            "asset_id": "VID-SAFE-{}".format(sample_id),
            "sample_id": sample_id,
            "label_dir": label_dir,
            "split": SPLIT,
            "candidate_for": ";".join(classify(metrics, noise_thr)),
            "review_status": "pending",
            "is_synthetic_degradation": "false",
            **metrics,
        })
    return rows


def degrade(source_asset, kind):
    """从真实片段派生受控退化变体；返回输出路径。"""
    import cv2
    import numpy as np

    src = os.path.join(config.DATASET_ROOT, SPLIT,
                       "0_safe_walkway_violation" if source_asset.startswith("0_")
                       else "4_safe_walkway",
                       source_asset + ".mp4")
    if not os.path.isfile(src):
        return None
    os.makedirs(DEGRADED_DIR, exist_ok=True)
    out = os.path.join(DEGRADED_DIR, "{}-{}.mp4".format(source_asset, kind))

    cap = cv2.VideoCapture(src)
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    writer = cv2.VideoWriter(out, cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    rng = np.random.default_rng(20260808)
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            if kind == "occlusion":
                # 近场大块遮挡（模拟手掌/挡板挡在镜头前）
                cv2.rectangle(frame, (int(w * 0.15), int(h * 0.35)),
                              (int(w * 0.85), int(h)), (38, 40, 42), -1)
            elif kind == "dark":
                frame = (frame.astype(np.float32) * 0.18).astype(np.uint8)
            elif kind == "blowout":
                frame = np.clip(frame.astype(np.float32) * 3.2 + 90, 0, 255).astype(np.uint8)
            elif kind == "noise":
                # 高增益噪声：压缩会吃掉高频，σ=42 时仍低于语料阈值，故用 σ=110
                frame = np.clip(frame.astype(np.float32) +
                                rng.normal(0, 110, frame.shape), 0, 255).astype(np.uint8)
            writer.write(frame)
    finally:
        writer.release()
        cap.release()
    return out


def build_sheet(paths, out_path, title):
    """把多条变体各取 3 帧拼成一张联系表。"""
    import cv2
    import numpy as np

    tiles = []
    for path in paths:
        if path is None:
            continue
        cap = cv2.VideoCapture(path)
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        for k in (1, total // 2, max(1, total - 2)):
            cap.set(cv2.CAP_PROP_POS_FRAMES, k)
            ok, frame = cap.read()
            if not ok:
                continue
            tile = cv2.resize(frame, (300, 169))
            name = os.path.splitext(os.path.basename(path))[0].split("-")[-1]
            cv2.rectangle(tile, (0, 0), (300, 22), (0, 0, 0), -1)
            cv2.putText(tile, name, (5, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.5,
                        (0, 255, 255), 1)
            tiles.append(tile)
        cap.release()
    if not tiles:
        return None
    while len(tiles) % 3:
        tiles.append(np.zeros_like(tiles[0]))
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    grid = np.vstack([np.hstack(tiles[i:i + 3]) for i in range(0, len(tiles), 3)])
    header = np.zeros((34, grid.shape[1], 3), np.uint8)
    cv2.putText(header, title, (6, 23), cv2.FONT_HERSHEY_SIMPLEX, 0.62,
                (255, 255, 255), 1)
    cv2.imwrite(out_path, np.vstack([header, grid]))
    return out_path


def degraded_cases():
    """生成四组退化变体并测量（候选标签由 main 按真实语料阈值统一填写）。"""
    source = "0_te21"
    cases = []
    for kind in ("occlusion", "dark", "blowout", "noise"):
        path = degrade(source, kind)
        if path is None:
            print("  ! 无法生成 {}（缺原片 {}）".format(kind, source))
            continue
        metrics = measure(path)
        row = {
            "asset_id": os.path.splitext(os.path.basename(path))[0],
            "sample_id": source,
            "split": "derived",
            "label_dir": "0_safe_walkway_violation",
            "degradation": kind,
            "path": config.rel_to_root(path),
            "expected": kind,
            "review_status": "pending",
            "is_synthetic_degradation": "true",
            "candidate_for": "",
        }
        if metrics:
            row.update(metrics)
        cases.append(row)
    return cases


def write_csv(rows, path=OUT_CSV):
    fields = ["asset_id", "sample_id", "split", "label_dir", "degradation",
              "candidate_for", "review_status", "is_synthetic_degradation",
              "luma_mean", "luma_std", "black_ratio", "blowout_ratio",
              "texture", "hf_flat", "temporal_jitter", "occlusion_ratio",
              "frames", "path", "expected"]
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for row in rows:
            w.writerow(row)


def summary(real_rows, cases):
    flagged = [r for r in real_rows if r["candidate_for"]]
    dist = {
        "real_total": len(real_rows),
        "real_flagged": len(flagged),
        "flagged_assets": [r["sample_id"] for r in flagged],
        "luma_mean": {
            "min": round(min(r["luma_mean"] for r in real_rows), 2),
            "p50": round(statistics.median([r["luma_mean"] for r in real_rows]), 2),
            "max": round(max(r["luma_mean"] for r in real_rows), 2),
        },
        "occlusion_ratio_max": round(
            max(r["occlusion_ratio"] for r in real_rows), 4),
        "hf_flat_max": round(max((r["hf_flat"] or 0) for r in real_rows), 3),
        "thresholds": THRESHOLDS,
        "degraded_cases": [
            {"degradation": c["degradation"], "triggered": c["candidate_for"],
             "path": c["path"]} for c in cases
        ],
    }
    return dist


def noise_threshold_from(real_rows):
    return noise_threshold([r["hf_flat"] for r in real_rows if r.get("hf_flat") is not None])


def load_real_rows(path=OUT_CSV):
    """读回已测的真实片段行（--degraded-only 复用，避免重复筛 57 条）。"""
    if not os.path.isfile(path):
        return []
    rows = []
    with open(path, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            if row.get("is_synthetic_degradation") != "false":
                continue
            for key in ("luma_mean", "luma_std", "occlusion_ratio", "hf_flat"):
                try:
                    row[key] = float(row[key]) if row.get(key) not in (None, "") else None
                except ValueError:
                    row[key] = None
            rows.append(row)
    return rows


def check_system_branch(rows):
    """把受控退化样本送进现场研判服务的缺口判断，确认真的会被判为「不可判读」。"""
    import cv2
    from safety_agent.review.judge import judgeable as check_judgeable

    results = []
    for row in rows:
        path = os.path.join(ROOT, row["path"])
        cap = cv2.VideoCapture(path)
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 1
        cap.set(cv2.CAP_PROP_POS_FRAMES, total // 2)
        ok, frame = cap.read()
        cap.release()
        if not ok:
            results.append({"degradation": row["degradation"], "ok": False,
                            "reason": "无法读取派生片段"})
            continue
        judgeable, reason = check_judgeable(frame)
        results.append({"degradation": row["degradation"],
                        "ok": judgeable, "reason": reason})
        print("  judgeable({:<10}) -> {} {}".format(
            row["degradation"], "可判读" if judgeable else "不可判读",
            reason or ""))
    return results


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--screen-only", action="store_true")
    ap.add_argument("--degraded-only", action="store_true",
                    help="复用已测真实片段，只重做受控退化变体")
    args = ap.parse_args(argv)

    if args.degraded_only:
        real = load_real_rows()
        if not real:
            print("没有可复用的真实片段结果，先完整跑一次")
            return 2
    else:
        print("筛查 {} 划分通道类片段：".format(SPLIT), flush=True)
        real = screen()
    cases = [] if args.screen_only else degraded_cases()

    noise_thr = noise_threshold_from(real)
    for row in cases:
        row["candidate_for"] = ";".join(classify(row, noise_thr)) if row.get("luma_mean") else ""
        print("  合成 {:<10} -> {}".format(row["degradation"],
                                        row["candidate_for"] or "未触发任何阈值"))
    sheet = None
    if cases:
        sheet = build_sheet([os.path.join(ROOT, c["path"]) for c in cases],
                            os.path.join(SHEET_DIR, "boundary-degraded.jpg"),
                            "受控退化变体（合成，仅用于验证缺证分支）")

    rows = real + cases
    write_csv(rows)
    info = summary(real, cases)
    info["noise_threshold"] = round(noise_thr, 3)
    if cases:
        info["system_branch"] = check_system_branch(cases)
        info["system_branch_all_insufficient"] = all(
            not c["ok"] for c in info["system_branch"])
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump({"generated_at": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
                   **info}, f, ensure_ascii=False, indent=2)

    print("\n真实片段 {} 条，命中阈值 {} 条".format(
        info["real_total"], info["real_flagged"]))
    print("亮度 min/p50/max = {}/{}/{}".format(
        info["luma_mean"]["min"], info["luma_mean"]["p50"], info["luma_mean"]["max"]))
    print("遮挡代理最大值 = {}  高频噪声最大值 = {}（阈值 {}）".format(
        info["occlusion_ratio_max"], info["hf_flat_max"], round(noise_thr, 3)))
    for case in info["degraded_cases"]:
        print("  合成 {:<10} 触发: {}".format(case["degradation"],
                                          case["triggered"] or "无"))
    if sheet:
        print("联系表: {}".format(config.rel_to_root(sheet)))
    print("已写入 {} 与 {}".format(config.rel_to_root(OUT_CSV),
                               config.rel_to_root(OUT_JSON)))
    return 0


if __name__ == "__main__":
    sys.exit(main())

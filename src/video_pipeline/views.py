#!/usr/bin/env python3
"""机位（视角）分组与 camera_id / area_id / device_id 分配。

数据集本身没有相机与区域编码，编码只能来自项目内部约定：

1. **归属以 `camera_map.json` 为准**——视角成员与 camera/area/device 编码取自 C 侧
   `机位编码映射_待确认.csv`；
2. **本地背景聚类只作交叉校验**——同一机位片段背景几乎相同，用各片段逐像素中值帧
   作为背景、按平均绝对差聚类；结果缓存到 `out/views.json`，用 `--check` 与
   `camera_map.json` 比对，不一致的边界样例会被列出而不是被静默改写。

用法:
    python src/video_pipeline/views.py           # 计算/读取聚类结果并列出视角
    python src/video_pipeline/views.py --check   # 与 camera_map.json 交叉校验
    python src/video_pipeline/views.py --force   # 忽略缓存重新聚类
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from video_pipeline import config  # noqa: E402
from video_pipeline.extract import asset_video_path  # noqa: E402

VIEW_JSON = os.path.join(config.OUT_DIR, "views.json")
CAMERA_JSON = os.path.join(os.path.dirname(os.path.abspath(__file__)), "camera_map.json")

# 只有通道类片段参与视角聚类（与 C 侧口径一致：test 下 0_* 与 4_* 共 57 段）
CLUSTER_LABEL_DIRS = ("0_safe_walkway_violation", "4_safe_walkway")
CLUSTER_SPLITS = ("test",)

THUMB = (160, 90)
SAMPLE_STEP = 10
DIST_THRESHOLD = 8.0

UNKNOWN = {"camera_id": "CAM-UNKNOWN", "area_id": "AREA-UNKNOWN",
           "device_id": None, "view_group": None, "source": "unassigned",
           "status": "unassigned", "note": None}

_view_map = None
_camera_map = None
_explicit_map = None


def _background(asset):
    """逐像素中值帧作为背景，返回 8U 灰度图；读取失败返回 None。"""
    import cv2
    import numpy as np

    cap = cv2.VideoCapture(asset_video_path(asset))
    if not cap.isOpened():
        cap.release()
        return None
    keep = []
    try:
        idx = 0
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            if idx % SAMPLE_STEP == 0:
                small = cv2.resize(frame, THUMB, interpolation=cv2.INTER_AREA)
                keep.append(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY))
            idx += 1
    finally:
        cap.release()
    if not keep:
        return None
    return np.median(np.stack(keep), axis=0).astype("uint8")


def _cluster(asset_ids, backgrounds, threshold=DIST_THRESHOLD):
    """贪心聚类，仅用于交叉校验：以每个未分配片段为种子吸收阈值内片段。"""
    import numpy as np

    n = len(asset_ids)
    dist = np.zeros((n, n))
    for i in range(n):
        for j in range(i + 1, n):
            d = float(np.abs(backgrounds[i].astype("float") -
                             backgrounds[j].astype("float")).mean())
            dist[i, j] = dist[j, i] = d

    assigned = [-1] * n
    groups = []
    for i in range(n):
        if assigned[i] != -1:
            continue
        members = [i]
        assigned[i] = len(groups)
        for j in range(i + 1, n):
            if assigned[j] == -1 and dist[i, j] < threshold:
                members.append(j)
                assigned[j] = len(groups)
        groups.append(members)
    return groups


def label_groups(groups, asset_ids):
    """按段数降序编号 V1..Vn，同段数按首个 asset_id 排序，保证编号稳定。"""
    ordered = sorted(groups, key=lambda g: (-len(g), asset_ids[g[0]]))
    return {"V{}".format(k + 1): [asset_ids[i] for i in g]
            for k, g in enumerate(ordered)}


def compute(inventory):
    """对通道类片段做背景聚类，返回 {asset_id: "Vn"} 与分组明细。"""
    assets = [v for v in inventory.values()
              if v.get("label_dir") in CLUSTER_LABEL_DIRS
              and v.get("split") in CLUSTER_SPLITS
              and v.get("decodable")]
    assets.sort(key=lambda v: v["asset_id"])
    if not assets:
        return {}, {}

    print("  聚类视角：{} 段通道类片段…".format(len(assets)))
    backgrounds, kept = [], []
    for a in assets:
        bg = _background(a)
        if bg is None:
            print("  ! 背景读取失败，跳过 {}".format(a["asset_id"]))
            continue
        backgrounds.append(bg)
        kept.append(a["asset_id"])

    groups = _cluster(kept, backgrounds)
    labeled = label_groups(groups, kept)
    asset_to_view = {}
    for view, members in labeled.items():
        for asset_id in members:
            asset_to_view[asset_id] = view
    return asset_to_view, labeled


def save(asset_to_view, grouped):
    payload = {
        "schema_version": config.SCHEMA_VERSION,
        "method": "median background + mean abs diff < {}".format(DIST_THRESHOLD),
        "thumb": list(THUMB),
        "sample_step": SAMPLE_STEP,
        "label_dirs": list(CLUSTER_LABEL_DIRS),
        "splits": list(CLUSTER_SPLITS),
        "total": len(asset_to_view),
        "views": {v: {"count": len(m), "members": sorted(m)}
                  for v, m in sorted(grouped.items(),
                                     key=lambda kv: int(kv[0][1:]))},
        "asset_to_view": asset_to_view,
    }
    os.makedirs(config.OUT_DIR, exist_ok=True)
    with open(VIEW_JSON, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    return payload


def load_or_compute(inventory=None, force=False):
    """读取缓存的聚类结果；缺失或强制时重新计算并写回。"""
    global _view_map
    if _view_map is not None and not force:
        return _view_map
    if not force and os.path.isfile(VIEW_JSON):
        with open(VIEW_JSON, encoding="utf-8") as f:
            payload = json.load(f)
        _view_map = payload.get("asset_to_view", {})
        return _view_map

    if inventory is None:
        from video_pipeline.extract import load_inventory
        inventory = load_inventory()
    asset_to_view, grouped = compute(inventory)
    save(asset_to_view, grouped)
    _view_map = asset_to_view
    return _view_map


def load_camera_map():
    global _camera_map
    if _camera_map is None:
        with open(CAMERA_JSON, encoding="utf-8") as f:
            _camera_map = json.load(f)
    return _camera_map


def explicit_view_map():
    """camera_map.json 里显式登记的 {asset_id: "Vn"}（权威归属）。"""
    global _explicit_map
    if _explicit_map is None:
        cmap = load_camera_map()
        mapping = {}
        for view, entry in (cmap.get("views") or {}).items():
            for sample_id in entry.get("members") or []:
                mapping["VID-SAFE-{}".format(sample_id)] = view
        _explicit_map = mapping
    return _explicit_map


def resolve_camera(asset, view_map=None):
    """解析 camera_id / area_id / device_id。

    优先级：camera_map.json 显式成员（含面板类 label_dir）> 本地聚类 > 未分配。
    """
    cmap = load_camera_map()

    by_dir = (cmap.get("label_dirs") or {}).get(asset.get("label_dir"))
    if by_dir and by_dir.get("camera_id"):
        return {"camera_id": by_dir["camera_id"], "area_id": by_dir["area_id"],
                "device_id": by_dir.get("device_id"), "view_group": None,
                "source": "camera_map.json:label_dir", "status": cmap.get("status"),
                "note": by_dir.get("note")}

    asset_id = asset["asset_id"]
    view = explicit_view_map().get(asset_id)
    source = "camera_map.json:view"
    if not view:
        views_map = _view_map if view_map is None else view_map
        view = (views_map or {}).get(asset_id)
        source = "cluster_only"

    if not view:
        note = (cmap.get("unlisted") or {}).get(asset_id.replace("VID-SAFE-", ""))
        return dict(UNKNOWN, source="unassigned", note=note)

    entry = (cmap.get("views") or {}).get(view) or {}
    camera_id = entry.get("camera_id")
    return {
        "camera_id": camera_id or UNKNOWN["camera_id"],
        "area_id": entry.get("area_id") or UNKNOWN["area_id"],
        "device_id": entry.get("device_id"),
        "view_group": view,
        "source": source,
        "status": cmap.get("status") if camera_id else "view_without_camera",
        "note": entry.get("note"),
    }


def check():
    """把本地聚类结果与 camera_map.json 的显式归属逐条比对。"""
    cmap = load_camera_map()
    explicit = {k.replace("VID-SAFE-", ""): v for k, v in explicit_view_map().items()}
    clustered = {k.replace("VID-SAFE-", ""): v
                 for k, v in (load_or_compute() or {}).items()}

    ids = sorted(set(explicit) | set(clustered))
    diffs = [(a, explicit.get(a), clustered.get(a)) for a in ids
             if explicit.get(a) != clustered.get(a)]
    same = len(ids) - len(diffs)

    print("口径比对：camera_map {} 段 / 本地聚类 {} 段 / 一致 {} 段 / 差异 {} 段".format(
        len(explicit), len(clustered), same, len(diffs)))
    for asset_id, c_view, m_view in diffs:
        note = (cmap.get("unlisted") or {}).get(asset_id)
        if note:
            reason = note
        elif c_view and not m_view:
            reason = "本地聚类未覆盖"
        elif m_view and not c_view:
            reason = "camera_map 未登记"
        else:
            reason = "边界样例（归属存疑，以 camera_map 为准）"
        print("  {:<8} camera_map={:<3} 聚类={:<3} {}".format(
            asset_id, c_view or "—", m_view or "—", reason))
    return 0 if not diffs else 1


def main(argv=None):
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="忽略缓存重新聚类")
    ap.add_argument("--check", action="store_true", help="与 camera_map.json 交叉校验")
    args = ap.parse_args(argv)

    if not os.path.isfile(config.INVENTORY_JSON):
        print("缺少清单，请先运行 inventory.py")
        return 2

    from video_pipeline.extract import load_inventory
    inventory = load_inventory()

    if args.check:
        rc = check()
        print("\n结论：{}".format("一致" if rc == 0 else "存在差异（见上，以 camera_map 为准）"))
        return rc

    if args.force and os.path.isfile(VIEW_JSON):
        os.remove(VIEW_JSON)
    load_or_compute(inventory, force=args.force)

    with open(VIEW_JSON, encoding="utf-8") as f:
        payload = json.load(f)
    cmap = load_camera_map()
    print("\n视角分组（{} 段）".format(payload["total"]))
    for view, info in payload["views"].items():
        cam = (cmap.get("views") or {}).get(view) or {}
        print("  {:<3} {:>3} 段  camera={:<12} area={:<8} 例: {}".format(
            view, info["count"], cam.get("camera_id") or "—",
            cam.get("area_id") or "—", ", ".join(info["members"][:4])))
    print("\n已写入: {}".format(config.rel_to_project(VIEW_JSON)))
    return 0


if __name__ == "__main__":
    sys.exit(main())

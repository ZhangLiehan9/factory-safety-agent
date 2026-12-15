"""历史溯源：事件 → 设备 → 历史事件与整改措施 → 原片片段。"""
from __future__ import annotations

import re
from pathlib import Path

from .. import config

NOTICE = "模拟关联。H01 与主案共用原片，H04 为新增模拟记录。"
ERROR_TEXT = "整改工具不可用，保留原事件并转人工复核"
ASSET_RE = re.compile(r"[04]_te[0-9]+")


def video_for_asset(asset):
    """在本地数据集 test 目录里定位片段文件（用于判断本机有无副本）。"""
    if not ASSET_RE.fullmatch(str(asset or "")):
        return None
    return next(Path(config.TEST_VIDEO_DIR).glob("{0}_*/{1}.mp4".format(asset[0], asset)), None)


def trace(event_id, archive, cards=None, events=None, video_lookup=None):
    """返回 {items, notice} 或 {error, items: []}。"""
    lookup = video_lookup or video_for_asset
    card = (cards or {}).get(event_id) or {}
    device = card.get("device_id")
    if not device and events is not None:
        event = events.get(event_id)
        device = (event or {}).get("device_id")
    if not device:
        return {"error": "缺少设备映射，请复核", "items": []}
    try:
        rows = archive.history_rows()
        items = []
        for row in rows:
            if row["device"] != device:
                continue
            items.append(dict(
                row,
                path=[event_id, device, row["id"], row["action"]],
                available=bool(lookup(row["asset"])),
                local_playback="{}/api/clip/{}#t={},{}".format(
                    config.PUBLIC_BASE_URL, row["asset"], row["start"], row["end"]),
            ))
        items.sort(key=lambda item: item["asset"])
        return {"items": items, "notice": NOTICE}
    except (OSError, KeyError, ValueError):
        return {"error": ERROR_TEXT, "items": []}

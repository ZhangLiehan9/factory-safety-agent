"""模拟档案仓库：只读访问 data/archives/archive.json。

档案内容（SOP、设备、工单、整改、许可、来源清单）由 ``tools/`` 下的生成器产出，
运行时只读索引，不依赖 openpyxl / python-docx。所有记录均为课程设计模拟档案，
与公开视频之间是模拟关联。
"""
from __future__ import annotations

import json
from pathlib import Path

from .. import config


class Archive:
    def __init__(self, path=None):
        self.path = Path(path) if path else config.ARCHIVE_JSON
        self._data = None

    @property
    def data(self):
        if self._data is None:
            with open(self.path, encoding="utf-8") as f:
                self._data = json.load(f)
        return self._data

    # ---------------- SOP ----------------
    def sop_versions(self):
        return sorted(self.data.get("sops", {}))

    def sop(self, version):
        return self.data.get("sops", {}).get(version)

    def sop_clauses(self, version):
        """返回 {条款号: 正文}。"""
        sop = self.sop(version) or {}
        return {str(number): clause["text"]
                for number, clause in (sop.get("clauses") or {}).items()}

    def sop_document(self, version):
        """返回 markdown 形式的 SOP 原文（供版本比较接口使用）。"""
        clauses = (self.sop(version) or {}).get("clauses") or {}
        lines = ["车间安全作业规程（模拟）{}".format(version), ""]
        for number in sorted(clauses, key=lambda x: int(x)):
            clause = clauses[number]
            lines.append("## 第 {} 条 {}".format(number, clause.get("title", "")))
            lines.append("")
            lines.append(clause["text"])
            lines.append("")
        return "\n".join(lines)

    # ---------------- 设备 / 工单 / 整改 / 许可 ----------------
    def devices(self):
        return list(self.data.get("devices") or [])

    def device(self, device_id):
        for row in self.devices():
            if row.get("device_id") == device_id:
                return row
        return None

    def work_orders(self):
        return list(self.data.get("work_orders") or [])

    def work_order_for_event(self, event_id):
        for row in self.work_orders():
            if row.get("event_id") == event_id and row.get("work_order_id"):
                return row
        return None

    def work_order(self, work_order_id):
        for row in self.work_orders():
            if row.get("work_order_id") == work_order_id:
                return row
        return None

    def work_order_state(self, event_id):
        for row in self.work_orders():
            if row.get("event_id") == event_id:
                return row.get("工单状态") or ""
        return ""

    def rectifications(self):
        return list(self.data.get("rectifications") or [])

    def history_rows(self):
        """整改记录 -> 历史溯源行（结构化、可直接返回给工具）。"""
        rows = []
        for raw in self.rectifications():
            asset = str(raw.get("关联历史视频片段", "")).split(".mp4")[0]
            span = str(raw.get("片段起止时间(秒)", "")).split("（")[0]
            try:
                start, end = (float(x) for x in span.split("-"))
            except ValueError:
                continue
            rows.append({
                "id": raw.get("历史事件ID"),
                "event_id": raw.get("event_id"),
                "device": raw.get("device_id"),
                "asset": asset,
                "action": raw.get("整改措施"),
                "start": start,
                "end": end,
                "source": "整改记录",
                "kind": "安全反例" if asset.startswith("4_") else "同类通道样例",
                "clause": "SOP_v1.0.md §1",
                "date": "2025-06-10",
                "simulated": True,
            })
        return rows

    def permits(self):
        return list(self.data.get("permits") or [])

    def permits_for(self, work_order_id):
        return [row for row in self.permits()
                if row.get("work_order_id") == work_order_id]

    # ---------------- 来源清单与映射 ----------------
    def event_sources(self):
        return list(self.data.get("event_sources") or [])

    def event_source(self, event_id):
        for row in self.event_sources():
            if row.get("event_id") == event_id:
                return row
        return None

    def release_seed(self):
        path = config.RELEASES_SEED
        if path.is_file():
            with open(path, encoding="utf-8") as f:
                return json.load(f)
        return []

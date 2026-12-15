#!/usr/bin/env python3
"""把 data/archives 下的模拟档案整理成运行时可读的索引 data/archives/archive.json。

运行时（规则引擎、事件卡、历史溯源、MCP 工具）只读该 JSON，不再依赖
openpyxl / python-docx。重新生成档案后运行本脚本刷新索引：

    python tools/build_mock_archives.py     # 改档案源数据后（可选）
    python tools/build_knowledge_base.py    # 生成知识库文本版
    python tools/build_archive_index.py     # 刷新 archive.json
"""
import csv
import json
import os
import re
from datetime import datetime

from docx import Document
from openpyxl import load_workbook

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARCHIVES = os.path.join(ROOT, "data", "archives")
OUT = os.path.join(ARCHIVES, "archive.json")


def _clean(value):
    return "" if value is None else value


def xlsx_rows(name):
    ws = load_workbook(os.path.join(ARCHIVES, name)).active
    it = ws.iter_rows(values_only=True)
    header = [str(c) if c is not None else "" for c in next(it)]
    return [{h: _clean(c) for h, c in zip(header, row)} for row in it
            if any(c is not None for c in row)]


def csv_rows(name):
    path = os.path.join(ARCHIVES, name)
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def docx_clauses(name):
    doc = Document(os.path.join(ARCHIVES, name))
    clauses = {}
    pending = None
    for para in doc.paragraphs:
        text = para.text.strip()
        if not text:
            continue
        match = re.match(r"第\s*(\d+)\s*条\s*(.*)", text)
        if match and str(para.style.name).startswith("Heading"):
            pending = (match.group(1), match.group(2))
            continue
        if pending and pending[0] not in clauses:
            clauses[pending[0]] = {"title": pending[1], "text": text}
            pending = None
    return clauses


def md_clauses(name):
    path = os.path.join(ARCHIVES, name)
    with open(path, encoding="utf-8-sig") as f:
        lines = [line.rstrip("\n") for line in f]
    clauses = {}
    current = None
    for line in lines:
        match = re.match(r"##\s*第\s*(\d+)\s*条\s*(.*)", line)
        if match:
            current = (match.group(1), match.group(2).strip())
            continue
        if current and str(current[0]) not in clauses and line.strip():
            clauses[current[0]] = {"title": current[1], "text": line.strip()}
            current = None
    return clauses


def build():
    sops = {
        "v1.0": {
            "version": "v1.0",
            "effective_from": "2025-01-01",
            "file": "SOP_v1.0.docx",
            "status": "published",
            "clauses": docx_clauses("SOP_v1.0.docx"),
        },
        "v2.0": {
            "version": "v2.0",
            "effective_from": "2026-01-01",
            "file": "SOP_v2.0.docx",
            "status": "published",
            "clauses": docx_clauses("SOP_v2.0.docx"),
        },
    }
    if os.path.isfile(os.path.join(ARCHIVES, "SOP_v3.0.md")):
        sops["v3.0"] = {
            "version": "v3.0",
            "effective_from": "2026-04-01",
            "file": "SOP_v3.0.md",
            "status": "candidate",
            "clauses": md_clauses("SOP_v3.0.md"),
        }
    return {
        "schema_version": "1.0",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "note": "全部为课程设计模拟档案；与公开视频之间为模拟关联，不是真实企业记录。",
        "sops": sops,
        "devices": xlsx_rows("设备台账.xlsx"),
        "work_orders": xlsx_rows("工单记录.xlsx"),
        "rectifications": xlsx_rows("整改记录.xlsx"),
        "permits": csv_rows("作业许可.csv"),
        "event_sources": csv_rows("来源清单.csv"),
        "camera_mapping": csv_rows("机位编码映射_待确认.csv"),
        "event_id_map": csv_rows("event_id_映射对照.csv"),
    }


def main():
    payload = build()
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    print("已写入", OUT)
    print("  SOP 版本:", ", ".join(sorted(payload["sops"])))
    for key in ("devices", "work_orders", "rectifications", "permits",
                "event_sources", "camera_mapping"):
        print("  {:<14} {} 条".format(key, len(payload[key])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

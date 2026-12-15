# -*- coding: utf-8 -*-
"""把模拟档案转成纯文本 Markdown，供知识库上传使用。

背景：xlsx/docx 依赖服务端解析组件（unstructured / LibreOffice 等），
团队服务器上的 Nexent 若缺这些组件会显示"解析失败"。.md/.txt 走纯文本解析，
通常不依赖额外组件，可作为可检索的等价替代。

设计：每个实体写成独立小节（键值对），避免表格行被分块切断。
运行：python tools/build_knowledge_base.py
"""
import csv
import os
from openpyxl import load_workbook
from docx import Document

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = os.path.join(ROOT, "data", "archives")
OUT = os.path.join(ROOT, "data", "knowledge_base")
os.makedirs(OUT, exist_ok=True)

DISCLAIMER = (
    "> 本文件为课程设计模拟材料，非真实企业档案。设备、工单、整改记录均为独立生成的模拟数据；"
    "公开视频片段与模拟档案之间为模拟关联，不得称为真实对应。"
)


def xlsx_rows(name):
    ws = load_workbook(os.path.join(BASE, name)).active
    it = ws.iter_rows(values_only=True)
    header = [str(c) if c is not None else "" for c in next(it)]
    rows = []
    for r in it:
        rows.append({h: ("" if c is None else str(c)) for h, c in zip(header, r)})
    return header, rows


def entity_doc(title, header, rows, id_field, intro):
    lines = [f"# {title}", "", DISCLAIMER, "", intro, ""]
    for r in rows:
        lines.append(f"## {id_field}：{r[id_field]}")
        lines.append("")
        for h in header:
            if h == id_field:
                continue
            v = r[h].replace("\n", " ")
            lines.append(f"- {h}：{v}")
        lines.append("")
    return "\n".join(lines)


# ---------- 1. 设备台账 ----------
h, rows = xlsx_rows("设备台账.xlsx")
txt = entity_doc(
    "设备台账（模拟）", h, rows, "device_id",
    "说明：area_id 按视角聚类统一为 AREA-A（V1–V6 场景均为通道）；"
    "camera_id 按视角分组：V4→CAM-A01、V2→CAM-A02、V3→CAM-A03；面板类未参与聚类，挂 AREA-B/CAM-B01。"
    "同一 device_id 在知识图谱中对应同一设备节点，不代表真实物理设备。",
)
p = os.path.join(OUT, "设备台账.md")
open(p, "w", encoding="utf-8").write(txt)
print("生成", p)

# ---------- 2. 工单记录 ----------
h, rows = xlsx_rows("工单记录.xlsx")
lines = ["# 工单记录（模拟）", "", DISCLAIMER, "",
         "说明：work_order_id 为空表示该事件缺少授权工单（业务缺证）。"
         "EVT-0_te23-001 故意留空用于演示补证前后判断变化；"
         "EVT-0_te29-001 / EVT-0_te16-001 为空属画面缺证维度，不是业务工单缺失。两者不得混为一谈。", ""]
for r in rows:
    key = r["work_order_id"] or "（无工单）" + r["event_id"]
    lines.append(f"## 工单：{key}")
    lines.append("")
    for k in h:
        if k == "work_order_id":
            continue
        lines.append(f"- {k}：{r[k].replace(chr(10), ' ')}")
    lines.append("")
p = os.path.join(OUT, "工单记录.md")
open(p, "w", encoding="utf-8").write("\n".join(lines))
print("生成", p)

# ---------- 3. 整改记录 ----------
h, rows = xlsx_rows("整改记录.xlsx")
txt = entity_doc(
    "整改记录（模拟）", h, rows, "历史事件ID",
    "说明：每条记录是当前事件与一条历史事件的模拟关联，用于验证"
    "「事件→设备→历史事件→整改」多跳检索。历史事件事发 2025-06-10，"
    "按事发时间命中当时有效的 SOP v1.0；当前事件 2026-03-10 命中 v2.0。",
)
p = os.path.join(OUT, "整改记录.md")
open(p, "w", encoding="utf-8").write(txt)
print("生成", p)

# ---------- 4. 两版 SOP ----------
for name in ["SOP_v1.0.docx", "SOP_v2.0.docx"]:
    d = Document(os.path.join(BASE, name))
    lines = []
    for para in d.paragraphs:
        t = para.text.strip()
        if not t:
            continue
        if para.style.name.startswith("Heading"):
            level = 1 if "0" in para.style.name else 2
            lines.append("#" * level + " " + t)
        else:
            lines.append(t)
        lines.append("")
    lines = [lines[0], "", DISCLAIMER, ""] + lines[1:]
    p = os.path.join(OUT, name.replace(".docx", ".md"))
    open(p, "w", encoding="utf-8").write("\n".join(lines))
    print("生成", p)

# ---------- 5. 来源清单（事件→原片映射，便于按 ID 检索）----------
src = os.path.join(BASE, "来源清单.csv")
rows = list(csv.DictReader(open(src, encoding="utf-8-sig")))
cols = list(rows[0].keys())
lines = ["# 事件与原片映射清单（来源清单）", "", DISCLAIMER, "",
         "说明：视频来自公开数据集 Mendeley xjmtb22pff 官方 test 划分（无音轨）。"
         "证据区间采用标注样例的事件子区间。"
         "视频本身非模拟，但视频与工单/整改/设备记录之间的关系为模拟关联。", ""]
for r in rows:
    lines.append(f"## {r['event_id']}")
    lines.append("")
    for k in cols:
        if k in ("event_id", "原顺序号_old_id"):
            continue
        v = str(r[k]).replace("\n", " ")
        lines.append(f"- {k}：{v}")
    lines.append("")
p = os.path.join(OUT, "来源清单.md")
open(p, "w", encoding="utf-8").write("\n".join(lines))
# ---------- 6. SOP v3（候选版本）----------
v3_src = os.path.join(BASE, "SOP_v3.0.md")
if os.path.isfile(v3_src):
    p = os.path.join(OUT, "SOP_v3.0.md")
    open(p, "w", encoding="utf-8").write(open(v3_src, encoding="utf-8-sig").read())
    print("生成", p)

print("全部完成：", OUT)

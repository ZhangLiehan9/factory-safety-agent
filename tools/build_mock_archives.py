# -*- coding: utf-8 -*-
"""模拟档案生成器：来源清单 + 三张业务档案 + 两版 SOP + 机位/许可/映射表。

生成结果写入 ``data/archives/``：

- ``来源清单.csv``：事件→原片的映射与元数据（时长/帧数/有效帧率取自
  ``media.inventory`` 实测，时间换算一律以有效帧率为准）
- ``设备台账.xlsx`` / ``工单记录.xlsx`` / ``整改记录.xlsx``：模拟业务档案
- ``SOP_v1.0.docx`` / ``SOP_v2.0.docx``：两版模拟规程
- ``event_id_映射对照.csv``、``机位编码映射_待确认.csv``：编码与追溯表
- ``作业许可.csv``：检修许可（供 v3 许可核验分支）

所有业务关联均为模拟，公开视频与模拟档案之间不得称为真实关联。
运行：python tools/build_mock_archives.py（需要 openpyxl、python-docx）
"""
import csv
import os
from openpyxl import Workbook
from docx import Document

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "archives")

# ---------- 主 6 段（与 samples.csv 完全对齐）----------
# 元数据（时长/帧数/有效帧率）取自 media.inventory 的实测输出。
# sha256：0_te21/0_te23/4_te5 来自服务器 subset_manifest.csv；4_te6 为本地副本实测
# （三段已知值已与本地副本比对一致，故同来源链可信）；0_te29/0_te16 本地无副本，仍待补。
META_SRC = "media.inventory 实测（var/artifacts/video_inventory.csv）"
VIDEOS = [
    dict(old_id="EVT-001", event_id="EVT-0_te21-001", file="0_te21.mp4", label_dir="0_safe_walkway_violation",
         semantic="通道越界（不安全）", dur="10.4512", frames=252, fps_nom="25", fps_eff="24.1121",
         sha="d6590425f1cf2571b9a145f5bb6ae54af6d78fcc5fb77434f01c4d0f016afdb5",
         sha_src="subset_manifest.csv（已与本地副本实测一致）",
         task="巡检/召回", role="正例", b_range="1.0-8.5", view="V4", device="DEV-A01",
         use="主事件正例，配完整工单"),
    dict(old_id="EVT-002", event_id="EVT-0_te23-001", file="0_te23.mp4", label_dir="0_safe_walkway_violation",
         semantic="通道越界（不安全）", dur="10.4776", frames=241, fps_nom="25", fps_eff="23.0015",
         sha="e2c053d84413775e6becaf0dc2a1dd69cbfbb47a5747704345ede650d1987a7f",
         sha_src="subset_manifest.csv（已与本地副本实测一致）",
         task="巡检/召回", role="正例", b_range="0.5-7.0", view="V2", device="DEV-A02",
         use="正例；另用于业务缺证演示（故意无工单）"),
    dict(old_id="EVT-003", event_id="EVT-4_te5-001", file="4_te5.mp4", label_dir="4_safe_walkway",
         semantic="通道正常通行（安全）", dur="10.4396", frames=262, fps_nom="25", fps_eff="25.0967",
         sha="e1625075af049a642505e815cbf3243499fcdc136422c2ecf5725cab5c4bc9eb",
         sha_src="subset_manifest.csv（已与本地副本实测一致）",
         task="巡检/召回", role="相似反例", b_range="3.8-9.8", view="V4", device="DEV-A01",
         use="同 V4 视角反例，验证误报排除"),
    dict(old_id="EVT-004", event_id="EVT-4_te6-001", file="4_te6.mp4", label_dir="4_safe_walkway",
         semantic="通道正常通行（安全）", dur="10.4133", frames=260, fps_nom="25", fps_eff="24.9681",
         sha="60a0181ccf9a1748cf7f9cf9e85214d0e068364d51c1013f24abd8d422decf1d",
         sha_src="本地副本实测（与 manifest 三段交叉校验一致，字节数匹配 inventory）",
         task="巡检/召回", role="相似反例", b_range="0.5-6.5", view="V4", device="DEV-A01",
         use="同 V4 视角反例，验证误报排除"),
    dict(old_id="EVT-005", event_id="EVT-0_te29-001", file="0_te29.mp4", label_dir="0_safe_walkway_violation",
         semantic="通道越界标签；画面目标远小不可判读", dur="12.9682", frames=322, fps_nom="25", fps_eff="24.83",
         sha="", sha_src="待从 subset_manifest.csv 补录（本地无副本）",
         task="巡检/召回", role="缺证（画面）", b_range="0.0-6.5", view="V3", device="DEV-A03",
         use="画面缺证样例：目标过远过小，无法判读是否越界"),
    dict(old_id="EVT-006", event_id="EVT-0_te16-001", file="0_te16.mp4", label_dir="0_safe_walkway_violation",
         semantic="通道越界标签；区间内未见可判读人员", dur="8.9811", frames=223, fps_nom="25", fps_eff="24.8299",
         sha="", sha_src="待从 subset_manifest.csv 补录（本地无副本）",
         task="巡检/召回", role="缺证（画面）", b_range="0.0-8.9", view="V3", device="DEV-A03",
         use="画面缺证样例：区间内无可判读人员目标"),
]

# 备选（降出主表，不进来源清单，仅留映射追溯）
BACKUP = [
    dict(old_id="EVT-old005", event_id="EVT-2_te12-001", file="2_te12.mp4", note="面板开启备选；不在 6 条主样例内，区间待补"),
    dict(old_id="EVT-old006", event_id="EVT-6_te12-001", file="6_te12.mp4", note="面板关闭备选；不在 6 条主样例内，区间待补"),
]

ID_MAP = {v["old_id"]: v["event_id"] for v in VIDEOS}

SOURCE = "Mendeley Data xjmtb22pff（官方 test 划分，保持 test 属性）"
LICENSE = "CC BY 4.0（依官方数据卡；正式提交前核对 Mendeley 页面）"
MODALITY = "视频（1920x1080 H.264，全部无音轨；元数据与哈希见对应列）"

# ---------- 1. 来源清单.csv ----------
manifest_path = os.path.join(OUT, "来源清单.csv")
with open(manifest_path, "w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f)
    w.writerow(["event_id", "原顺序号_old_id", "来源名称", "原样本ID", "标签目录", "可见语义", "任务类型",
                "可用模态", "证据区间(秒)", "区间来源", "时长(秒)", "帧数", "帧率_标称",
                "有效帧率_实测", "元数据来源", "sha256", "sha256来源", "许可备注", "本地相对路径",
                "用途说明", "关联性质", "参会角色", "视角组", "模拟device_id"])
    for v in VIDEOS:
        rel = f"SafeUnsafe_subset/test/{v['label_dir']}/{v['file']}"
        w.writerow([
            v["event_id"], v["old_id"], SOURCE, v["file"], v["label_dir"], v["semantic"], v["task"],
            MODALITY, v["b_range"],
            "samples.csv 事件子区间（人工标注）",
            v["dur"], v["frames"], v["fps_nom"], v["fps_eff"], META_SRC,
            v["sha"] if v["sha"] else "待补",
            v["sha_src"],
            LICENSE, rel, v["use"], "公开视频片段，与模拟档案为模拟关联", v["role"],
            v["view"], v["device"],
        ])
print("生成", manifest_path)

# ---------- 2. 三张 Excel 表 ----------
def save_xlsx(name, header, rows):
    wb = Workbook()
    ws = wb.active
    ws.append(header)
    for r in rows:
        ws.append(r)
    p = os.path.join(OUT, name)
    wb.save(p)
    print("生成", p)

# 设备台账：area 统一 AREA-A（视角聚类 V1-V6 全是通道场景），camera 按视角分组。
# 原 CAM-A02 的"出口/补拍"是早期臆造语义，已删除；V3 新增 CAM-A03。
save_xlsx("设备台账.xlsx",
    ["device_id", "区域", "area_id", "camera_id", "设备型号", "状态", "备注"],
    [
        ["DEV-A01", "通道 A（视角聚类 V4）", "AREA-A", "CAM-A01", "固定监控摄像机", "在线",
         "模拟档案；V4 视角，含 0_te21 正例与 4_te5/4_te6 反例，同视角可比"],
        ["DEV-B01", "配电柜 B", "AREA-B", "CAM-B01", "固定监控摄像机", "在线",
         "模拟档案；面板类备选链（2_te12/6_te12），未参与视角聚类"],
        ["DEV-A02", "通道 A（视角聚类 V2）", "AREA-A", "CAM-A02", "固定监控摄像机", "在线",
         "模拟档案；V2 视角，含 0_te23；同视角反例 4_te9（人员过小不可直接判读）"],
        ["DEV-A03", "通道 A（视角聚类 V3）", "AREA-A", "CAM-A03", "固定监控摄像机", "在线",
         "模拟档案；V3 视角，含画面缺证样例 0_te29/0_te16"],
    ])

# 工单记录：device_id 按视角分组；业务缺证用 0_te23 故意无工单；
# 画面缺证 0_te29/0_te16 无工单并注明是画面维度。
# 「工单状态」列与图谱 Event.work_order_status 取值一致：
#   present / missing_business / not_applicable_visual_gap
save_xlsx("工单记录.xlsx",
    ["work_order_id", "event_id", "device_id", "工单状态", "授权人", "授权时段", "作业类型", "备注"],
    [
        ["WO-20260310-01", "EVT-0_te21-001", "DEV-A01", "present", "张安全员", "2026-03-10 08:00-10:00", "通道巡检", "模拟档案；有授权，核对齐备（V4）"],
        ["", "EVT-0_te23-001", "DEV-A02", "missing_business", "", "", "", "模拟档案；业务缺证：故意缺授权工单，用于补证前后判断变化（V2）"],
        ["WO-20260310-03", "EVT-4_te5-001", "DEV-A01", "present", "张安全员", "2026-03-10 08:00-10:00", "通道巡检", "模拟档案；正常通行反例（V4）"],
        ["WO-20260310-04", "EVT-4_te6-001", "DEV-A01", "present", "张安全员", "2026-03-10 08:00-10:00", "通道巡检", "模拟档案；正常通行反例（V4）"],
        ["WO-20260410-01", "EVT-0_te21-001", "DEV-A01", "present", "张安全员", "2026-04-10 08:00-10:00", "通道检修", "模拟档案；配合 v3 检修许可场景"],
        ["", "EVT-0_te29-001", "DEV-A03", "not_applicable_visual_gap", "", "", "", "模拟档案；画面缺证（目标不可判读），非业务工单缺证（V3）"],
        ["", "EVT-0_te16-001", "DEV-A03", "not_applicable_visual_gap", "", "", "", "模拟档案；画面缺证（无可判读人员），非业务工单缺证（V3）"],
    ])

# 整改记录：历史溯源链。片段起止时间按标注事件子区间；历史事件 ID 为模拟档案。
save_xlsx("整改记录.xlsx",
    ["event_id", "device_id", "历史事件ID", "整改措施", "关联历史视频片段", "片段起止时间(秒)", "适用SOP版本", "备注"],
    [
        ["EVT-0_te21-001", "DEV-A01", "EVT-H01", "加设通道地面标识并安排班前会宣贯",
         "0_te21.mp4（同源公开视频，模拟关联）", "1.0-8.5（标注事件子区间）", "SOP_v1.0",
         "模拟档案；事发 2025-06-10，按事发时间命中当时版本（V4）"],
        ["EVT-0_te23-001", "DEV-A02", "EVT-H02", "补录越界作业授权并复核当班巡检路线",
         "0_te23.mp4（同源公开视频，模拟关联）", "0.5-7.0（标注事件子区间）", "SOP_v1.0",
         "模拟档案；历史事件用于演示补证后的判断变化（V2）"],
        ["EVT-4_te5-001", "DEV-A01", "EVT-H03", "复核通道标线可视性并调整巡检路线",
         "4_te5.mp4（同源公开视频，模拟关联）", "3.8-9.8（标注事件子区间）", "SOP_v1.0",
         "模拟档案；反例侧历史事件，用于误报排除链验证（V4）"],
        ["EVT-0_te21-001", "DEV-A01", "EVT-H04", "模拟复核通道边界标识并登记复查结果",
         "0_te22.mp4（模拟关联）", "1.0-5.0（演示窗口，并非人工标注的违规起止点）", "SOP_v1.0",
         "模拟档案；同类样例记录，用于历史溯源演示"],
    ])

# ---------- 3. 两版 SOP ----------
def write_sop(name, version, effective, rule, extra):
    doc = Document()
    doc.add_heading(f"车间安全作业规程（模拟）{version}", level=0)
    doc.add_paragraph("说明：本文件为课程设计模拟材料，非真实企业规程；条款差异用于验证本体增量更新与按事发时间检索适用版本。")
    doc.add_paragraph(f"版本：{version}")
    doc.add_paragraph(f"生效时间：{effective}")
    doc.add_heading("第 1 条 通道通行管理", level=1)
    doc.add_paragraph(rule)
    doc.add_heading("第 2 条 设备面板管理", level=1)
    doc.add_paragraph("设备检修后，面板盖板必须闭合；开启状态须有对应工单与授权人记录。")
    doc.add_heading("第 3 条 记录与复核", level=1)
    doc.add_paragraph(extra)
    p = os.path.join(OUT, name)
    doc.save(p)
    print("生成", p)

write_sop("SOP_v1.0.docx", "v1.0", "2025-01-01 00:00:00",
          "人员越过划定的安全通道边界即触发告警。",
          "告警事件须留存视频片段、设备编号、授权工单与当班记录，供事后复核。")
write_sop("SOP_v2.0.docx", "v2.0", "2026-01-01 00:00:00",
          "人员越过划定的安全通道边界且持续超过 5 秒才触发告警；短暂越界不触发。",
          "告警事件须留存视频片段、设备编号、授权工单与当班记录，供事后复核；本版新增持续时长判定与复核要点。")

# ---------- 4. event_id 过渡映射表（含降为备选的两段）----------
map_path = os.path.join(OUT, "event_id_映射对照.csv")
with open(map_path, "w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f)
    w.writerow(["原顺序号_old_id", "event_id", "原样本ID", "是否在当前6条样例", "参会角色", "事件区间(秒)", "视角组", "模拟device_id", "备注"])
    for v in VIDEOS:
        sid = v["file"].replace(".mp4", "")
        w.writerow([v["old_id"], v["event_id"], sid, "是", v["role"], v["b_range"], v["view"], v["device"], ""])
    for b in BACKUP:
        sid = b["file"].replace(".mp4", "")
        w.writerow([b["old_id"], b["event_id"], sid, "否", "备选（已降出主表）", "未覆盖", "未参与视角聚类", "DEV-B01", b["note"]])
print("生成", map_path)

# ---------- 5. 机位编码映射 ----------
view_path = os.path.join(OUT, "机位编码映射_待确认.csv")
VIEW_MAP = [
    ["视角组", "主案例片段", "段数(全量)", "包含片段(节选)", "场景语义", "建议area_id", "建议camera_id", "对应device_id", "分配依据", "状态"],
    ["V4", "0_te21 / 4_te5 / 4_te6", "4", "0_te21 / 4_te5 / 4_te6 / 4_te20", "通道（绿色安全通道+黄色标线）",
     "AREA-A", "CAM-A01", "DEV-A01",
     "同视角内正反例可比：0_te21(正) 与 4_te5/4_te6(反) 同属 V4", "建议已回传，待团队确认"],
    ["V2", "0_te23", "13", "0_te22 / 0_te23 / 4_te1-3 / 4_te7-9 / 4_te21-25", "通道",
     "AREA-A", "CAM-A02", "DEV-A02",
     "0_te23 属 V2，与 4_te9 背景差 0.00；不能与 V4 的反例配对", "建议已回传，待团队确认"],
    ["V3", "0_te29 / 0_te16", "8", "0_te15-17 / 0_te24 / 0_te29-32", "通道",
     "AREA-A", "CAM-A03", "DEV-A03",
     "两个画面缺证样例所在视角；分配后才能填事件卡 camera_id", "建议已回传，待团队确认"],
    ["V1", "—", "25", "0_te1-6 / 0_te12-14 / 0_te18-20 / 0_te25-28 / 4_te10-18", "通道",
     "AREA-A", "暂不分配", "—", "主案例未使用，不阻塞图谱验收", "未纳入主案例"],
    ["V5", "—", "3", "0_te7-9", "通道", "AREA-A", "暂不分配", "—", "主案例未使用，不阻塞图谱验收", "未纳入主案例"],
    ["V6", "—", "2", "0_te10 / 0_te11", "通道", "AREA-A", "暂不分配", "—", "主案例未使用，不阻塞图谱验收", "未纳入主案例"],
    ["面板类(不在V分组)", "—", "—", "2_te12 / 6_te12", "配电柜面板开闭",
     "AREA-B", "CAM-B01", "DEV-B01",
     "聚类只覆盖 0_* 与 4_* 共 57 段；面板类未参与聚类", "备选，待团队确认"],
]
with open(view_path, "w", newline="", encoding="utf-8-sig") as f:
    csv.writer(f).writerows(VIEW_MAP)
print("生成", view_path)

# ---------- 6. 作业许可（模拟）：v3 检修许可核验分支 ----------
permit_path = os.path.join(OUT, "作业许可.csv")
with open(permit_path, "w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f)
    w.writerow(["permit_id", "work_order_id", "area_id", "device_id",
                "valid_from", "valid_to", "state", "备注"])
    w.writerows([
        ["PERMIT-20260410-01", "WO-20260410-01", "AREA-A", "DEV-A01",
         "2026-04-10", "2026-04-10", "valid", "模拟档案；v3 检修许可有效分支"],
        ["PERMIT-20260401-02", "WO-20260410-01", "AREA-B", "DEV-B01",
         "2026-04-01", "2026-04-10", "valid", "模拟档案；覆盖区域不匹配（AREA-B）"],
        ["PERMIT-20251231-03", "WO-20260410-01", "AREA-A", "DEV-A01",
         "2025-12-31", "2025-12-31", "expired", "模拟档案；许可已过期"],
    ])
print("生成", permit_path)

print("全部完成，输出目录：", OUT)
print("event_id 过渡映射：", ID_MAP)

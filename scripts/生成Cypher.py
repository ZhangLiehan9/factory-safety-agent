# -*- coding: utf-8 -*-
"""从成员 C 现有交付物生成 Neo4j 最小图谱的导入脚本 + 验证查询。

输入：来源清单.csv / 设备台账.xlsx / 工单记录.xlsx / 整改记录.xlsx
输出：导入图谱.cypher（自包含 MERGE，可重复运行，不依赖文件路径）
      验证查询.cypher（8 条验收查询，含队长"给定 ID 可查原片和记录"）

设计原则：
- 业务关系一律标 nature='simulated'，不把公开视频与模拟档案说成真实关联。
- Event 节点带 video_file / time_range，满足"可查原片"。
- 预建 GOVERNED_BY 关系，并用 occurred_at + 生效期做动态校验。
- 全部用 MERGE，幂等；约束用 IF NOT EXISTS。
"""
import csv
import os
from openpyxl import load_workbook

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARCHIVES = os.path.join(ROOT, "data", "archives")
GRAPH = os.path.join(ROOT, "data", "graph")


def q(v):
    """Cypher 字符串字面量，单引号转义。"""
    if v is None:
        return "null"
    return "'" + str(v).replace("\\", "\\\\").replace("'", "\\'") + "'"


def num(v):
    try:
        return str(float(v))
    except (TypeError, ValueError):
        return "null"


def xrows(name):
    ws = load_workbook(os.path.join(ARCHIVES, name)).active
    it = ws.iter_rows(values_only=True)
    header = list(next(it))
    return [dict(zip(header, r)) for r in it if any(c is not None for c in r)]


def crows(name):
    with open(os.path.join(ARCHIVES, name), encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


manifest = crows("来源清单.csv")
devices = xrows("设备台账.xlsx")
orders = xrows("工单记录.xlsx")
rects = xrows("整改记录.xlsx")

# SOP 条款与两版 docx 保持一致
SOPS = [
    ("v1.0", "2025-01-01", "2026-01-01",
     "人员越过划定的安全通道边界即触发告警。", "SOP_v1.0.docx"),
    ("v2.0", "2026-01-01", None,
     "人员越过划定的安全通道边界且持续超过 5 秒才触发告警；短暂越界不触发。", "SOP_v2.0.docx"),
]
CURRENT_EVENT_DATE = "2026-03-10"
HIST_EVENT_DATE = "2025-06-10"

L = []


def add(s=""):
    L.append(s)


# ==================== 文件头 ====================
add("// ============================================================================")
add("// 成员 C · Neo4j 最小图谱导入脚本（自动生成，改表后重跑 生成Cypher.py）")
add("// 数据来源：来源清单.csv / 设备台账.xlsx / 工单记录.xlsx / 整改记录.xlsx")
add("// 对齐口径：event_id=B 格式；time_range=B samples.csv 事件子区间；")
add("//           camera_id 按 B 的 V1-V6 背景聚类分配；area 统一 AREA-A（通道场景）")
add("// 运行方式：Neo4j Browser 全选执行，或 cypher-shell -f 导入图谱.cypher")
add("// 幂等性：全部 MERGE + 约束 IF NOT EXISTS，可重复运行")
add("// ⚠️ 模拟声明：设备/工单/整改/历史事件/版本命中均为课程设计模拟档案；")
add('//    公开视频片段与模拟业务档案之间只允许称"模拟关联"，不得称真实对应。')
add("// ============================================================================")
add()
add("// 0. 清空库（默认注释。）仅在专用测试库需要重来时取消注释，会删掉整库所有节点和关系！")
add("// MATCH (n) DETACH DELETE n;")
add()

# ==================== 1. 约束 ====================
add("// ---------- 1. 唯一性约束（Neo4j 5.x 语法；4.x 改为 ON ... ASSERT ... IS UNIQUE） ----------")
constraints = [
    ("event_id_unique", "Event", "event_id"),
    ("device_id_unique", "Device", "device_id"),
    ("area_id_unique", "Area", "area_id"),
    ("wo_id_unique", "WorkOrder", "work_order_id"),
    ("gap_id_unique", "EvidenceGap", "gap_id"),
    ("hist_id_unique", "HistoricalEvent", "event_id"),
    ("rect_id_unique", "Rectification", "rect_id"),
    ("sop_ver_unique", "SOP", "version"),
]
for cname, label, prop in constraints:
    add(f"CREATE CONSTRAINT {cname} IF NOT EXISTS FOR (n:{label}) REQUIRE n.{prop} IS UNIQUE;")
add()

# ==================== 2. 区域 ====================
add("// ---------- 2. 区域节点（V1-V6 均为通道场景，area 统一 AREA-A；面板类 AREA-B 为备选） ----------")
areas = {}
for d in devices:
    areas[str(d["area_id"])] = str(d["区域"]).split("（")[0]
for aid, aname in sorted(areas.items()):
    add(f"MERGE (a:Area {{area_id:{q(aid)}}})")
    add(f"SET a.name={q(aname)}, a.is_simulated=true, a.note={q('模拟档案；区域划分非真实工厂数据')};")
add()

# ==================== 3. SOP ====================
add('// ---------- 3. SOP 版本节点（生效时间用于"按事发时间命中当时条款"） ----------')
for ver, eff, end, clause, fname in SOPS:
    add(f"MERGE (s:SOP {{version:{q(ver)}}})")
    add(f"SET s.effective_from={q(eff)}, s.effective_to={q(end)},")
    add(f"    s.clause={q(clause)}, s.source_file={q(fname)}, s.is_simulated=true;")
add()

# ==================== 4. 设备 ====================
add('// ---------- 4. 设备节点（camera_id 按 B 视角聚类；DEV-A02 已删"出口/补拍"臆造语义） ----------')
for d in devices:
    did = str(d["device_id"])
    name = str(d["区域"])
    note = str(d["备注"] or "")
    view = "V4" if "V4" in name else "V2" if "V2" in name else "V3" if "V3" in name else "未聚类"
    add(f"MERGE (d:Device {{device_id:{q(did)}}})")
    add(f"SET d.area_id={q(str(d['area_id']))}, d.camera_id={q(str(d['camera_id']))},")
    add(f"    d.name={q(name)}, d.view_group={q(view)},")
    add(f"    d.model={q(str(d['设备型号']))}, d.status={q(str(d['状态']))},")
    add(f"    d.is_simulated=true, d.note={q(note)};")
    add(f"MATCH (d:Device {{device_id:{q(did)}}}), (a:Area {{area_id:{q(str(d['area_id']))}}})")
    add("MERGE (d)-[:LOCATED_IN {nature:'simulated'}]->(a);")
add()

# ==================== 5. 事件 ====================
add('// ---------- 5. 事件节点（含 video_file / time_range，满足"给定 ID 可查原片"） ----------')
for m in manifest:
    eid = m["event_id"]
    sid = m["原样本ID"].replace(".mp4", "")
    label_dir = m["标签目录"]
    b_range = m["证据区间(秒)"]
    parts = b_range.split("-")
    start, end = (parts[0], parts[1]) if len(parts) == 2 else ("", "")
    role = m["参会角色"]
    view = m["B视角组"]
    did = m["模拟device_id"]
    is_visual_gap = "缺证" in role
    evidence_status = "insufficient" if is_visual_gap else "business_gap" if eid == "EVT-0_te23-001" else "pending_review"
    if eid == "EVT-0_te23-001":
        wo_status = "missing_business"
    elif is_visual_gap:
        wo_status = "not_applicable_visual_gap"
    else:
        wo_status = "present"
    add(f"MERGE (e:Event {{event_id:{q(eid)}}})")
    add(f"SET e.old_id={q(m['原C编号_old_id'])}, e.sample_id={q(sid)}, e.label_dir={q(label_dir)},")
    add(f"    e.video_file={q(sid + '.mp4')}, e.video_uri={q('saferaw://test/' + label_dir + '/' + sid + '.mp4')},")
    add(f"    e.time_range={q(b_range)}, e.start_time={num(start)}, e.end_time={num(end)},")
    add(f"    e.time_source={q('B samples.csv 事件子区间（review_status=pending）')},")
    add(f"    e.role={q(role)}, e.view_group={q(view)}, e.device_id={q(did)},")
    add(f"    e.occurred_at={q(CURRENT_EVENT_DATE)}, e.evidence_status={q(evidence_status)},")
    add(f"    e.work_order_status={q(wo_status)}, e.is_simulated=false,")
    add(f"    e.note={q(m['用途说明'] + '；与模拟业务档案为模拟关联')};")
    add(f"MATCH (e:Event {{event_id:{q(eid)}}}), (d:Device {{device_id:{q(did)}}})")
    add("MERGE (e)-[r:OCCURRED_ON]->(d)")
    add("SET r.nature='simulated', r.note='模拟关联：按 B 视角聚类分配机位，非真实物理设备对应';")
add()

# ==================== 6. 工单 ====================
add("// ---------- 6. 工单节点（仅 3 条有授权工单；0_te23 业务缺证、0_te29/0_te16 画面缺证均无工单） ----------")
for o in orders:
    wid = str(o["work_order_id"] or "").strip()
    if not wid:
        continue
    eid = str(o["event_id"])
    add(f"MERGE (w:WorkOrder {{work_order_id:{q(wid)}}})")
    add(f"SET w.event_id={q(eid)}, w.device_id={q(str(o['device_id']))},")
    add(f"    w.authorized_by={q(str(o['授权人']))}, w.authorized_window={q(str(o['授权时段']))},")
    add(f"    w.work_type={q(str(o['作业类型']))}, w.is_simulated=true,")
    add(f"    w.note={q(str(o['备注'] or '模拟档案'))};")
    add(f"MATCH (e:Event {{event_id:{q(eid)}}}), (w:WorkOrder {{work_order_id:{q(wid)}}})")
    add("MERGE (e)-[:HAS_WORK_ORDER {nature:'simulated'}]->(w);")
add()

# ==================== 7. 缺证节点 ====================
add("// ---------- 7. 缺证节点（业务缺证 vs 画面缺证，两种维度不可混为一条） ----------")
for m in manifest:
    eid = m["event_id"]
    sid = m["原样本ID"].replace(".mp4", "")
    role = m["参会角色"]
    if eid == "EVT-0_te23-001":
        gap_id, gtype, reason = "GAP-BIZ-0_te23", "business", "missing_authorization_work_order"
    elif "缺证" in role:
        gap_id = "GAP-VIS-" + sid
        gtype = "visual"
        reason = "target_not_judgeable" if sid == "0_te29" else "no_judgeable_person"
    else:
        continue
    add(f"MERGE (g:EvidenceGap {{gap_id:{q(gap_id)}}})")
    add(f"SET g.event_id={q(eid)}, g.gap_type={q(gtype)}, g.reason={q(reason)}, g.is_simulated=true,")
    add(f"    g.note={q('模拟档案；缺证判断用于验证补证前后结论变化')};")
    add(f"MATCH (e:Event {{event_id:{q(eid)}}}), (g:EvidenceGap {{gap_id:{q(gap_id)}}})")
    add("MERGE (e)-[:HAS_GAP {nature:'simulated'}]->(g);")
add()

# ==================== 8. 历史事件 + 整改 ====================
add("// ---------- 8. 历史事件与整改节点（历史链 EVT-H01/H02/H03，事发 2025-06-10 命中 SOP v1.0） ----------")
for r in rects:
    eid = str(r["event_id"])
    hid = str(r["历史事件ID"])
    rid = "RECT-" + hid
    did = str(r["device_id"])
    add(f"MERGE (h:HistoricalEvent {{event_id:{q(hid)}}})")
    add(f"SET h.device_id={q(did)}, h.occurred_at={q(HIST_EVENT_DATE)},")
    add(f"    h.video_file={q(str(r['关联历史视频片段']).split('（')[0])},")
    add(f"    h.time_range={q(str(r['片段起止时间(秒)']).split('（')[0])},")
    add(f"    h.is_simulated=true, h.note={q(str(r['备注'] or '模拟历史事件'))};")
    add(f"MERGE (rect:Rectification {{rect_id:{q(rid)}}})")
    add(f"SET rect.event_id={q(eid)}, rect.history_event_id={q(hid)},")
    add(f"    rect.action={q(str(r['整改措施']))}, rect.sop_version={q(str(r['适用SOP版本']))},")
    add(f"    rect.is_simulated=true, rect.note={q(str(r['备注'] or '模拟档案'))};")
    add(f"MATCH (e:Event {{event_id:{q(eid)}}}), (h:HistoricalEvent {{event_id:{q(hid)}}})")
    add("MERGE (e)-[rel:RELATED_HISTORY]->(h)")
    add("SET rel.relation_type='similar_case', rel.nature='simulated',")
    add("    rel.note='模拟关联：相似历史案例，非真实同一事件';")
    add(f"MATCH (d:Device {{device_id:{q(did)}}}), (h:HistoricalEvent {{event_id:{q(hid)}}})")
    add("MERGE (d)-[:HAS_HISTORY {nature:'simulated'}]->(h);")
    add(f"MATCH (h:HistoricalEvent {{event_id:{q(hid)}}}), (rect:Rectification {{rect_id:{q(rid)}}})")
    add("MERGE (h)-[:HAS_RECTIFICATION {nature:'simulated'}]->(rect);")
add()

# ==================== 9. SOP 版本命中 ====================
add("// ---------- 9. 版本命中（历史事件 2025-06-10→v1.0；当前事件 2026-03-10→v2.0） ----------")
add("MATCH (h:HistoricalEvent), (s:SOP {version:'v1.0'})")
add("MERGE (h)-[g:GOVERNED_BY]->(s)")
add("SET g.basis='事发时间 2025-06-10 命中 v1.0 生效期', g.nature='simulated';")
add("MATCH (e:Event), (s:SOP {version:'v2.0'})")
add("MERGE (e)-[g:GOVERNED_BY]->(s)")
add("SET g.basis='事发时间 2026-03-10 命中 v2.0 生效期', g.nature='simulated';")
add()
add("// 导入完成。接着运行 验证查询.cypher 核对两条验收路径。")

with open(os.path.join(GRAPH, "导入图谱.cypher"), "w", encoding="utf-8") as f:
    f.write("\n".join(L) + "\n")
print("生成", os.path.join(GRAPH, "导入图谱.cypher"))

# ==================== 验证查询 ====================
V = []
V.append("// ============================================================================")
V.append("// 成员 C · Neo4j 图谱验证查询（逐条执行，截图可作为验收证据）")
V.append("// 预期：查询2 同时返回原片、工单/历史事件/整改、SOP 版本；")
V.append("//       查询4 历史事件=v1.0、当前事件=v2.0；查询5 动态匹配结果与查询4一致。")
V.append("// ============================================================================")
V.append("")
V.append("// 查询1：图谱规模（确认 8 类节点都已导入）")
V.append("MATCH (n) RETURN labels(n) AS 节点类型, count(*) AS 数量 ORDER BY 数量 DESC;")
V.append("")
V.append("// 查询2【队长验收核心】：给定 event_id 同时查原片 + 业务记录")
V.append("MATCH (e:Event {event_id:'EVT-0_te21-001'})")
V.append("OPTIONAL MATCH (e)-[:OCCURRED_ON]->(d:Device)")
V.append("OPTIONAL MATCH (e)-[:HAS_WORK_ORDER]->(w:WorkOrder)")
V.append("OPTIONAL MATCH (e)-[:HAS_GAP]->(g:EvidenceGap)")
V.append("OPTIONAL MATCH (e)-[:RELATED_HISTORY]->(h:HistoricalEvent)")
V.append("OPTIONAL MATCH (h)-[:HAS_RECTIFICATION]->(r:Rectification)")
V.append("OPTIONAL MATCH (e)-[:GOVERNED_BY]->(s:SOP)")
V.append("RETURN e.event_id, e.video_file, e.time_range, d.camera_id, d.area_id,")
V.append("       w.work_order_id, g.gap_type, h.event_id AS 历史事件, r.action AS 整改措施,")
V.append("       s.version AS SOP版本, s.clause AS 条款;")
V.append("")
V.append("// 查询3【多跳路径】：事件→设备→历史事件→整改记录（M4 按设备检索历史的依据）")
V.append("MATCH p=(e:Event {event_id:'EVT-0_te21-001'})-[:OCCURRED_ON]->(d:Device)")
V.append("       -[:HAS_HISTORY]->(h:HistoricalEvent)-[:HAS_RECTIFICATION]->(r:Rectification)")
V.append("RETURN p;")
V.append("")
V.append("// 查询4：事件/历史事件 → 适用 SOP 版本 → 条款（预建关系）")
V.append("MATCH (n)-[:GOVERNED_BY]->(s:SOP)")
V.append("WHERE n:Event OR n:HistoricalEvent")
V.append("RETURN labels(n) AS 类型, n.event_id, n.occurred_at AS 事发时间,")
V.append("       s.version AS 版本, s.effective_from AS 生效, s.clause AS 条款")
V.append("ORDER BY n.occurred_at;")
V.append("")
V.append("// 查询5【按事发时间动态命中】：不依赖预建关系，用生效期算一遍，应与查询4一致")
V.append("MATCH (n) WHERE n:Event OR n:HistoricalEvent")
V.append("MATCH (s:SOP)")
V.append("WHERE n.occurred_at >= s.effective_from")
V.append("  AND (s.effective_to IS NULL OR n.occurred_at < s.effective_to)")
V.append("RETURN n.event_id, n.occurred_at AS 事发时间, s.version AS 计算版本, s.clause AS 条款")
V.append("ORDER BY n.occurred_at;")
V.append("")
V.append("// 查询6：两种缺证分开查（业务缺证 1 条 + 画面缺证 2 条）")
V.append("MATCH (e:Event)-[:HAS_GAP]->(g:EvidenceGap)")
V.append("RETURN e.event_id, e.role, g.gap_type, g.reason ORDER BY g.gap_type, e.event_id;")
V.append("")
V.append("// 查询7【同视角可比】：V4 的正例与两个反例应挂同一台模拟机位 CAM-A01")
V.append("MATCH (e:Event)-[:OCCURRED_ON]->(d:Device)")
V.append("WHERE d.view_group='V4'")
V.append("RETURN e.event_id, e.role, e.video_file, e.time_range, d.camera_id ORDER BY e.event_id;")
V.append("")
V.append("// 查询8：模拟关系统计（确认所有业务关系都标记为 simulated）")
V.append("MATCH ()-[r]->()")
V.append("RETURN type(r) AS 关系类型, count(r) AS 数量,")
V.append("       sum(CASE WHEN r.nature='simulated' THEN 1 ELSE 0 END) AS 模拟关系数")
V.append("ORDER BY 关系类型;")

with open(os.path.join(GRAPH, "验证查询.cypher"), "w", encoding="utf-8") as f:
    f.write("\n".join(V) + "\n")
print("生成", os.path.join(GRAPH, "验证查询.cypher"))

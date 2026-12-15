# -*- coding: utf-8 -*-
"""成员 C · T2「本体增量更新与行业规范对齐」增量图谱生成器。

在已导入的 8 类节点最小图谱基础上，追加 6 类节点及关系：
    Clause / SeedConcept / ChangeCandidate / ReviewRecord / ReleaseRecord / IndustryStandard

对应实施方案 T2 的五项现场验收证据：
    种子本体、候选差异、原文出处、审核记录、两个已发布版本
并支持展示：新版触发变更 / 历史事件查旧版 / 规范映射审核。

设计原则（与 生成Cypher.py 一致）：
- 全部 MERGE + 约束 IF NOT EXISTS，幂等，可重复运行；
- 只追加，不改动、不删除现有最小图谱的任何节点与关系；
- 业务关系标 nature='simulated'，不把模拟档案说成真实对应；
- 审核人/审核时间一律用占位或 null，不编造真实人名与日期；
- 行业规范节点为「正式来源待接入」占位，映射状态 pending，禁止编造国标号。

运行前置：先在 Neo4j 导入 导入图谱.cypher（本脚本 MATCH 现有 SOP / Event / HistoricalEvent）。
输出：更新流程图谱.cypher（增量导入）
      更新流程验证查询.cypher（Q9-Q16 验证查询，含 T2 五项证据自检）
"""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "graph")


def q(v):
    """Cypher 字符串字面量，单引号转义；None -> null。"""
    if v is None:
        return "null"
    return "'" + str(v).replace("\\", "\\\\").replace("'", "\\'") + "'"


# ==================== 源数据（逐字取自 知识库文本版/SOP_v1.0.md、SOP_v2.0.md） ====================
CLAUSES = [
    # (clause_id, version, clause_no, title, text, source_file, effective_from)
    ("CL-V1-01", "v1.0", 1, "通道通行管理", "人员越过划定的安全通道边界即触发告警。", "SOP_v1.0.docx", "2025-01-01"),
    ("CL-V1-02", "v1.0", 2, "设备面板管理", "设备检修后，面板盖板必须闭合；开启状态须有对应工单与授权人记录。", "SOP_v1.0.docx", "2025-01-01"),
    ("CL-V1-03", "v1.0", 3, "记录与复核", "告警事件须留存视频片段、设备编号、授权工单与当班记录，供事后复核。", "SOP_v1.0.docx", "2025-01-01"),
    ("CL-V2-01", "v2.0", 1, "通道通行管理", "人员越过划定的安全通道边界且持续超过 5 秒才触发告警；短暂越界不触发。", "SOP_v2.0.docx", "2026-01-01"),
    ("CL-V2-02", "v2.0", 2, "设备面板管理", "设备检修后，面板盖板必须闭合；开启状态须有对应工单与授权人记录。", "SOP_v2.0.docx", "2026-01-01"),
    ("CL-V2-03", "v2.0", 3, "记录与复核", "告警事件须留存视频片段、设备编号、授权工单与当班记录，供事后复核；本版新增持续时长判定与复核要点。", "SOP_v2.0.docx", "2026-01-01"),
]

# 专家种子本体：方案 §6「先用设备、区域、作业、工单、风险事件、条款和证据覆盖主案例」
SEEDS = [
    ("SEED-RISK", "风险事件", "事件", "车间内需要研判的安全事件，如通道越界"),
    ("SEED-AREA", "区域", "空间", "划定的物理或逻辑区域，如通道 AREA-A"),
    ("SEED-DEVICE", "设备", "对象", "区域内被监控或被作业的设备，如 DEV-A01"),
    ("SEED-WORK", "作业", "活动", "在设备上进行的检修、操作等活动"),
    ("SEED-WO", "工单", "记录", "授权作业的记录，含授权人、时段与范围"),
    ("SEED-CLAUSE", "条款", "规则", "SOP 中的一条规定，带版本与生效期"),
    ("SEED-EVIDENCE", "证据", "证据", "支撑研判的画面、时间区间与记录定位"),
]
SEED_LINKS = [
    ("SEED-RISK", "SEED-AREA", "HAS_LOCATION"),
    ("SEED-RISK", "SEED-DEVICE", "INVOLVES"),
    ("SEED-DEVICE", "SEED-AREA", "LOCATED_IN"),
    ("SEED-WO", "SEED-WORK", "AUTHORIZES"),
    ("SEED-WO", "SEED-DEVICE", "TARGETS"),
    ("SEED-RISK", "SEED-EVIDENCE", "REQUIRES_EVIDENCE"),
    ("SEED-CLAUSE", "SEED-RISK", "GOVERNS"),
]
CLAUSE_SEEDS = {
    "1": ["SEED-RISK", "SEED-AREA", "SEED-EVIDENCE"],
    "2": ["SEED-DEVICE", "SEED-WO", "SEED-WORK"],
    "3": ["SEED-EVIDENCE", "SEED-CLAUSE", "SEED-WO"],
}

# 候选差异：原文出处逐字取自两版 SOP；第 2 条两版一致，不生成候选。
CANDIDATES = [
    # (candidate_id, candidate_type, change_type, clause_no, v1_text, v2_text, source_location, reason, status)
    ("CC-CLAUSE-01", "clause_diff", "modified", 1,
     "人员越过划定的安全通道边界即触发告警。",
     "人员越过划定的安全通道边界且持续超过 5 秒才触发告警；短暂越界不触发。",
     "SOP_v1.0.docx 第1条 → SOP_v2.0.docx 第1条",
     "新增「持续超过 5 秒」阈值，排除短暂越界误报", "accepted"),
    ("CC-CLAUSE-03", "clause_diff", "modified", 3,
     "告警事件须留存视频片段、设备编号、授权工单与当班记录，供事后复核。",
     "告警事件须留存视频片段、设备编号、授权工单与当班记录，供事后复核；本版新增持续时长判定与复核要点。",
     "SOP_v1.0.docx 第3条 → SOP_v2.0.docx 第3条",
     "新增持续时长判定与复核要点", "accepted"),
    ("CC-STD-01", "standard_mapping", "proposed", 1,
     None,
     "人员越过划定的安全通道边界且持续超过 5 秒才触发告警；短暂越界不触发。",
     "SOP_v2.0.docx 第1条 → 正式行业规范（来源待团队提供）",
     "按方案要求建立模拟 SOP 到正式行业规范的映射；正式规范名与条款号待确认，禁止编造", "pending"),
]

# 审核记录：审核人不编造具体人名，审核时间留 null；accepted 两条演示「审核后发布」，pending 一条演示「规范映射审核」
REVIEWS = [
    # (review_id, candidate_id, decision, reviewer, reviewed_at, note, source_basis)
    ("REV-CC-CLAUSE-01", "CC-CLAUSE-01", "accepted", "模拟审核人（课程设计演示）", None,
     "演示「审核通过→发布」流程；非真实审核，正式提交前由团队复核签字", "SOP_v2.0.docx 第1条"),
    ("REV-CC-CLAUSE-03", "CC-CLAUSE-03", "accepted", "模拟审核人（课程设计演示）", None,
     "演示「审核通过→发布」流程；非真实审核，正式提交前由团队复核签字", "SOP_v2.0.docx 第3条"),
    ("REV-STD-01", "CC-STD-01", "pending", None, None,
     "规范映射审核待办：正式行业规范来源与条款号未提供，不得在演示中称已对齐", "待团队提供正式行业规范"),
]

RELEASES = [
    # (release_id, version, effective_from, changelog)
    ("REL-V1.0", "v1.0", "2025-01-01", "初始版本：越界即触发告警（模拟档案）"),
    ("REL-V2.0", "v2.0", "2026-01-01", "第1条改为越界持续超5秒；第3条新增持续时长判定与复核要点（模拟档案）"),
]

CURRENT_EVENT_DATE = "2026-03-10"
HIST_EVENT_DATE = "2025-06-10"

L = []


def add(s=""):
    L.append(s)


add("// ============================================================================")
add("// 成员 C · T2 本体增量更新图谱（自动生成，改数据后重跑 生成更新流程.py）")
add("// 前置：先导入 导入图谱.cypher（本脚本 MATCH 现有 SOP / Event / HistoricalEvent）")
add("// 内容：6 类新节点 + 关系，追加到最小图谱之上，不改动原有节点与关系")
add("// 幂等：全部 MERGE + 约束 IF NOT EXISTS，可重复运行")
add("// 证据对应：种子本体 / 候选差异 / 原文出处 / 审核记录 / 两个已发布版本 / 规范映射审核")
add("// ⚠️ 纪律：审核人、审核时间、行业规范来源均为占位或 null，未编造真实人名/日期/国标号")
add("// ============================================================================")
add()

add("// ---------- 1. 新增唯一性约束（Neo4j 5.x 语法） ----------")
for cname, label, prop in [
    ("clause_id_unique", "Clause", "clause_id"),
    ("seed_id_unique", "SeedConcept", "seed_id"),
    ("candidate_id_unique", "ChangeCandidate", "candidate_id"),
    ("review_id_unique", "ReviewRecord", "review_id"),
    ("release_id_unique", "ReleaseRecord", "release_id"),
    ("standard_id_unique", "IndustryStandard", "standard_id"),
]:
    add(f"CREATE CONSTRAINT {cname} IF NOT EXISTS FOR (n:{label}) REQUIRE n.{prop} IS UNIQUE;")
add()

add("// ---------- 2. Clause 条款节点（两版各 3 条，逐字取自 SOP md） ----------")
for cid, ver, no, title, text, src, eff in CLAUSES:
    add(f"MERGE (c:Clause {{clause_id:{q(cid)}}})")
    add(f"SET c.version={q(ver)}, c.clause_no={no}, c.title={q(title)}, c.text={q(text)},")
    add(f"    c.source_file={q(src)}, c.effective_from={q(eff)}, c.is_simulated=true;")
    add(f"MATCH (s:SOP {{version:{q(ver)}}}), (c:Clause {{clause_id:{q(cid)}}})")
    add("MERGE (s)-[r:HAS_CLAUSE {nature:'simulated'}]->(c);")
add()

add("// ---------- 3. SeedConcept 专家种子本体（7 个概念 + 内部关系） ----------")
for sid, name, cat, definition in SEEDS:
    add(f"MERGE (k:SeedConcept {{seed_id:{q(sid)}}})")
    add(f"SET k.name={q(name)}, k.category={q(cat)}, k.definition={q(definition)},")
    add("    k.origin='专家种子/人工确认', k.is_simulated=true;")
for a, b, rel in SEED_LINKS:
    add(f"MATCH (a:SeedConcept {{seed_id:{q(a)}}}), (b:SeedConcept {{seed_id:{q(b)}}})")
    add(f"MERGE (a)-[r:{rel} {{nature:'simulated'}}]->(b);")
for cid, ver, no, title, text, src, eff in CLAUSES:
    for sid in CLAUSE_SEEDS.get(str(no), []):
        add(f"MATCH (c:Clause {{clause_id:{q(cid)}}}), (k:SeedConcept {{seed_id:{q(sid)}}})")
        add("MERGE (c)-[r:MENTIONS {nature:'simulated'}]->(k);")
add()

add("// ---------- 4. IndustryStandard 占位节点（正式来源待团队提供，禁止编造国标号） ----------")
add("MERGE (std:IndustryStandard {standard_id:'IND-STD-PENDING'})")
add("SET std.name='正式行业规范（待接入）', std.source_status='pending_source',")
add("    std.note='方案要求使用正式来源；规范名与条款号须由团队提供，当前为占位，不得称已对齐',")
add("    std.is_simulated=false;")
add()

add("// ---------- 5. ChangeCandidate 候选差异（含原文出处 source_location） ----------")
for cid, ctype, chtype, no, v1t, v2t, src, reason, status in CANDIDATES:
    add(f"MERGE (cc:ChangeCandidate {{candidate_id:{q(cid)}}})")
    add(f"SET cc.candidate_type={q(ctype)}, cc.change_type={q(chtype)}, cc.clause_no={no},")
    add(f"    cc.v1_text={q(v1t)}, cc.v2_text={q(v2t)}, cc.source_location={q(src)},")
    add(f"    cc.reason={q(reason)}, cc.status={q(status)}, cc.is_simulated=true;")
    old = f"CL-V1-{no:02d}"
    new = f"CL-V2-{no:02d}"
    add(f"MATCH (cc:ChangeCandidate {{candidate_id:{q(cid)}}}), (c:Clause {{clause_id:{q(new)}}})")
    add("MERGE (cc)-[r:PROPOSES {nature:'simulated'}]->(c);")
    if ctype == "clause_diff":
        add(f"MATCH (cc:ChangeCandidate {{candidate_id:{q(cid)}}}), (c:Clause {{clause_id:{q(old)}}})")
        add("MERGE (cc)-[r:DIFF_OF {nature:'simulated'}]->(c);")
add()
add("// 规范映射候选 → 占位标准（映射审核状态 pending）")
add("MATCH (cc:ChangeCandidate {candidate_id:'CC-STD-01'}), (std:IndustryStandard {standard_id:'IND-STD-PENDING'})")
add("MERGE (cc)-[r:MAPS_TO {nature:'simulated', status:'pending', note:'正式来源待团队提供，禁止编造'}]->(std);")
add()

add("// ---------- 6. ReviewRecord 审核记录（审核人/时间不编造） ----------")
for rid, cid, decision, reviewer, reviewed_at, note, basis in REVIEWS:
    add(f"MERGE (rev:ReviewRecord {{review_id:{q(rid)}}})")
    add(f"SET rev.candidate_id={q(cid)}, rev.decision={q(decision)}, rev.reviewer={q(reviewer)},")
    add(f"    rev.reviewed_at={q(reviewed_at)}, rev.note={q(note)}, rev.source_basis={q(basis)},")
    add("    rev.is_simulated=true;")
    add(f"MATCH (rev:ReviewRecord {{review_id:{q(rid)}}}), (cc:ChangeCandidate {{candidate_id:{q(cid)}}})")
    add("MERGE (rev)-[r:REVIEWS {nature:'simulated'}]->(cc);")
add()

add("// ---------- 7. ReleaseRecord 两个已发布版本（v1.0 / v2.0） ----------")
for rid, ver, eff, changelog in RELEASES:
    add(f"MERGE (rel:ReleaseRecord {{release_id:{q(rid)}}})")
    add(f"SET rel.version={q(ver)}, rel.effective_from={q(eff)}, rel.changelog={q(changelog)},")
    add("    rel.status='published', rel.is_simulated=true;")
    add(f"MATCH (rel:ReleaseRecord {{release_id:{q(rid)}}}), (s:SOP {{version:{q(ver)}}})")
    add("MERGE (rel)-[r:PUBLISHES {nature:'simulated'}]->(s);")
add()
add("// 审核通过的记录 → 关联到 v2.0 发布（演示「审核后发布」）")
add("MATCH (rev:ReviewRecord)-[:REVIEWS]->(cc:ChangeCandidate), (rel:ReleaseRecord {release_id:'REL-V2.0'})")
add("WHERE rev.decision='accepted' AND cc.candidate_type='clause_diff'")
add("MERGE (rev)-[r:APPROVED_IN {nature:'simulated'}]->(rel);")
add()

add("// ---------- 8. 事件/历史事件 → 适用条款（按事发时间动态命中，历史事件查旧版） ----------")
add(f"// 当前事件事发 {CURRENT_EVENT_DATE} → v2.0 条款；历史事件事发 {HIST_EVENT_DATE} → v1.0 条款")
add("MATCH (e:Event), (c:Clause {version:'v2.0'})")
add(f"WHERE e.occurred_at >= '2026-01-01'")
add("MERGE (e)-[r:APPLIES_CLAUSE {nature:'simulated', basis:'事发时间命中 v2.0'}]->(c);")
add("MATCH (h:HistoricalEvent), (c:Clause {version:'v1.0'})")
add(f"WHERE h.occurred_at = {q(HIST_EVENT_DATE)}")
add("MERGE (h)-[r:APPLIES_CLAUSE {nature:'simulated', basis:'事发时间命中 v1.0'}]->(c);")
add()
add("// 导入完成。运行 更新流程验证查询.cypher 核对 T2 五项证据与三条展示路径。")

with open(os.path.join(OUT, "更新流程图谱.cypher"), "w", encoding="utf-8") as f:
    f.write("\n".join(L) + "\n")
print("生成", os.path.join(OUT, "更新流程图谱.cypher"), "语句数", sum(1 for x in L if x.strip().endswith(";")))

# ==================== 验证查询 Q9-Q16 ====================
V = []
V.append("// ============================================================================")
V.append("// 成员 C · T2 增量图谱验证查询（逐条执行，截图作为验收证据）")
V.append("// Q9-Q16 追加在原 验证查询.cypher（Q1-Q8）之后，编号连续，避免混淆")
V.append("// ============================================================================")
V.append("")
V.append("// 查询9：种子本体清单（7 个概念 + 内部关系，验证「种子本体」证据）")
V.append("MATCH (k:SeedConcept) RETURN k.seed_id, k.name, k.category, k.definition ORDER BY k.seed_id;")
V.append("")
V.append("// 查询10：条款节点（两版各 3 条，验证「原文出处」可落到条款）")
V.append("MATCH (s:SOP)-[:HAS_CLAUSE]->(c:Clause)")
V.append("RETURN s.version AS 版本, c.clause_no AS 条号, c.title AS 标题, c.text AS 条款原文, c.source_file AS 出处")
V.append("ORDER BY s.version, c.clause_no;")
V.append("")
V.append("// 查询11：候选差异 + 原文出处（验证「候选差异」证据）")
V.append("MATCH (cc:ChangeCandidate)")
V.append("RETURN cc.candidate_id, cc.candidate_type, cc.change_type, cc.clause_no,")
V.append("       cc.v1_text AS 旧条款原文, cc.v2_text AS 新条款原文, cc.source_location AS 原文出处, cc.status")
V.append("ORDER BY cc.candidate_id;")
V.append("")
V.append("// 查询12：审核记录（验证「审核记录」证据；审核人/时间为占位或 null）")
V.append("MATCH (rev:ReviewRecord)-[:REVIEWS]->(cc:ChangeCandidate)")
V.append("RETURN rev.review_id, rev.candidate_id, rev.decision, rev.reviewer, rev.reviewed_at, rev.note")
V.append("ORDER BY rev.review_id;")
V.append("")
V.append("// 查询13【两个已发布版本】：发布记录 + 变更说明 + 审核通过关联")
V.append("MATCH (rel:ReleaseRecord)-[:PUBLISHES]->(s:SOP)")
V.append("OPTIONAL MATCH (rev:ReviewRecord)-[:APPROVED_IN]->(rel)")
V.append("RETURN rel.release_id, s.version AS 版本, rel.effective_from AS 生效, rel.changelog AS 变更说明,")
V.append("       collect(rev.review_id) AS 已审核发布记录 ORDER BY s.version;")
V.append("")
V.append("// 查询14【规范映射审核】：应显示 pending，且标准节点标注「正式来源待接入」")
V.append("MATCH (cc:ChangeCandidate)-[m:MAPS_TO]->(std:IndustryStandard)")
V.append("OPTIONAL MATCH (rev:ReviewRecord)-[:REVIEWS]->(cc)")
V.append("RETURN cc.candidate_id, cc.source_location AS 原文出处, std.standard_id, std.name, std.source_status,")
V.append("       m.status AS 映射状态, rev.decision AS 审核状态, std.note;")
V.append("")
V.append("// 查询15【历史事件查旧版 + 当前事件查新版】：经 APPLIES_CLAUSE 命中具体条款")
V.append("MATCH (n)-[:APPLIES_CLAUSE]->(c:Clause)")
V.append("WHERE n:Event OR n:HistoricalEvent")
V.append("RETURN labels(n) AS 类型, n.event_id, n.occurred_at AS 事发时间, c.version AS 命中版本,")
V.append("       c.clause_no AS 条号, c.text AS 条款原文 ORDER BY n.occurred_at;")
V.append("")
V.append("// 查询16【T2 五项证据自检】：一次返回全部计数，便于截图核对")
V.append("MATCH (k:SeedConcept) WITH count(k) AS 种子本体")
V.append("MATCH (cc:ChangeCandidate) WITH 种子本体, count(cc) AS 候选差异")
V.append("MATCH (cc2:ChangeCandidate) WHERE cc2.source_location IS NOT NULL")
V.append("WITH 种子本体, 候选差异, count(cc2) AS 候选含原文出处")
V.append("MATCH (rev:ReviewRecord) WITH 种子本体, 候选差异, 候选含原文出处, count(rev) AS 审核记录")
V.append("MATCH (rel:ReleaseRecord) WHERE rel.status='published'")
V.append("RETURN 种子本体, 候选差异, 候选含原文出处, 审核记录, count(rel) AS 已发布版本;")

with open(os.path.join(OUT, "更新流程验证查询.cypher"), "w", encoding="utf-8") as f:
    f.write("\n".join(V) + "\n")
print("生成", os.path.join(OUT, "更新流程验证查询.cypher"), "查询数 8（Q9-Q16）")

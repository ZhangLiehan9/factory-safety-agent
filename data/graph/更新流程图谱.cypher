// ============================================================================
// 本体增量更新图谱（自动生成；改数据后重跑 tools/build_release_flow.py）
// 前置：先导入 导入图谱.cypher（本脚本 MATCH 现有 SOP / Event / HistoricalEvent）
// 内容：6 类新节点 + 关系，追加到最小图谱之上，不改动原有节点与关系
// 幂等：全部 MERGE + 约束 IF NOT EXISTS，可重复运行
// 证据对应：种子本体 / 候选差异 / 原文出处 / 审核记录 / 两个已发布版本 / 规范映射审核
// ⚠️ 纪律：审核人、审核时间、行业规范来源均为占位或 null，未编造真实人名/日期/国标号
// ============================================================================

// ---------- 1. 新增唯一性约束（Neo4j 5.x 语法） ----------
CREATE CONSTRAINT clause_id_unique IF NOT EXISTS FOR (n:Clause) REQUIRE n.clause_id IS UNIQUE;
CREATE CONSTRAINT seed_id_unique IF NOT EXISTS FOR (n:SeedConcept) REQUIRE n.seed_id IS UNIQUE;
CREATE CONSTRAINT candidate_id_unique IF NOT EXISTS FOR (n:ChangeCandidate) REQUIRE n.candidate_id IS UNIQUE;
CREATE CONSTRAINT review_id_unique IF NOT EXISTS FOR (n:ReviewRecord) REQUIRE n.review_id IS UNIQUE;
CREATE CONSTRAINT release_id_unique IF NOT EXISTS FOR (n:ReleaseRecord) REQUIRE n.release_id IS UNIQUE;
CREATE CONSTRAINT standard_id_unique IF NOT EXISTS FOR (n:IndustryStandard) REQUIRE n.standard_id IS UNIQUE;

// ---------- 2. Clause 条款节点（两版各 3 条，逐字取自 SOP md） ----------
MERGE (c:Clause {clause_id:'CL-V1-01'})
SET c.version='v1.0', c.clause_no=1, c.title='通道通行管理', c.text='人员越过划定的安全通道边界即触发告警。',
    c.source_file='SOP_v1.0.docx', c.effective_from='2025-01-01', c.is_simulated=true;
MATCH (s:SOP {version:'v1.0'}), (c:Clause {clause_id:'CL-V1-01'})
MERGE (s)-[r:HAS_CLAUSE {nature:'simulated'}]->(c);
MERGE (c:Clause {clause_id:'CL-V1-02'})
SET c.version='v1.0', c.clause_no=2, c.title='设备面板管理', c.text='设备检修后，面板盖板必须闭合；开启状态须有对应工单与授权人记录。',
    c.source_file='SOP_v1.0.docx', c.effective_from='2025-01-01', c.is_simulated=true;
MATCH (s:SOP {version:'v1.0'}), (c:Clause {clause_id:'CL-V1-02'})
MERGE (s)-[r:HAS_CLAUSE {nature:'simulated'}]->(c);
MERGE (c:Clause {clause_id:'CL-V1-03'})
SET c.version='v1.0', c.clause_no=3, c.title='记录与复核', c.text='告警事件须留存视频片段、设备编号、授权工单与当班记录，供事后复核。',
    c.source_file='SOP_v1.0.docx', c.effective_from='2025-01-01', c.is_simulated=true;
MATCH (s:SOP {version:'v1.0'}), (c:Clause {clause_id:'CL-V1-03'})
MERGE (s)-[r:HAS_CLAUSE {nature:'simulated'}]->(c);
MERGE (c:Clause {clause_id:'CL-V2-01'})
SET c.version='v2.0', c.clause_no=1, c.title='通道通行管理', c.text='人员越过划定的安全通道边界且持续超过 5 秒才触发告警；短暂越界不触发。',
    c.source_file='SOP_v2.0.docx', c.effective_from='2026-01-01', c.is_simulated=true;
MATCH (s:SOP {version:'v2.0'}), (c:Clause {clause_id:'CL-V2-01'})
MERGE (s)-[r:HAS_CLAUSE {nature:'simulated'}]->(c);
MERGE (c:Clause {clause_id:'CL-V2-02'})
SET c.version='v2.0', c.clause_no=2, c.title='设备面板管理', c.text='设备检修后，面板盖板必须闭合；开启状态须有对应工单与授权人记录。',
    c.source_file='SOP_v2.0.docx', c.effective_from='2026-01-01', c.is_simulated=true;
MATCH (s:SOP {version:'v2.0'}), (c:Clause {clause_id:'CL-V2-02'})
MERGE (s)-[r:HAS_CLAUSE {nature:'simulated'}]->(c);
MERGE (c:Clause {clause_id:'CL-V2-03'})
SET c.version='v2.0', c.clause_no=3, c.title='记录与复核', c.text='告警事件须留存视频片段、设备编号、授权工单与当班记录，供事后复核；本版新增持续时长判定与复核要点。',
    c.source_file='SOP_v2.0.docx', c.effective_from='2026-01-01', c.is_simulated=true;
MATCH (s:SOP {version:'v2.0'}), (c:Clause {clause_id:'CL-V2-03'})
MERGE (s)-[r:HAS_CLAUSE {nature:'simulated'}]->(c);

// ---------- 3. SeedConcept 专家种子本体（7 个概念 + 内部关系） ----------
MERGE (k:SeedConcept {seed_id:'SEED-RISK'})
SET k.name='风险事件', k.category='事件', k.definition='车间内需要研判的安全事件，如通道越界',
    k.origin='专家种子/人工确认', k.is_simulated=true;
MERGE (k:SeedConcept {seed_id:'SEED-AREA'})
SET k.name='区域', k.category='空间', k.definition='划定的物理或逻辑区域，如通道 AREA-A',
    k.origin='专家种子/人工确认', k.is_simulated=true;
MERGE (k:SeedConcept {seed_id:'SEED-DEVICE'})
SET k.name='设备', k.category='对象', k.definition='区域内被监控或被作业的设备，如 DEV-A01',
    k.origin='专家种子/人工确认', k.is_simulated=true;
MERGE (k:SeedConcept {seed_id:'SEED-WORK'})
SET k.name='作业', k.category='活动', k.definition='在设备上进行的检修、操作等活动',
    k.origin='专家种子/人工确认', k.is_simulated=true;
MERGE (k:SeedConcept {seed_id:'SEED-WO'})
SET k.name='工单', k.category='记录', k.definition='授权作业的记录，含授权人、时段与范围',
    k.origin='专家种子/人工确认', k.is_simulated=true;
MERGE (k:SeedConcept {seed_id:'SEED-CLAUSE'})
SET k.name='条款', k.category='规则', k.definition='SOP 中的一条规定，带版本与生效期',
    k.origin='专家种子/人工确认', k.is_simulated=true;
MERGE (k:SeedConcept {seed_id:'SEED-EVIDENCE'})
SET k.name='证据', k.category='证据', k.definition='支撑研判的画面、时间区间与记录定位',
    k.origin='专家种子/人工确认', k.is_simulated=true;
MATCH (a:SeedConcept {seed_id:'SEED-RISK'}), (b:SeedConcept {seed_id:'SEED-AREA'})
MERGE (a)-[r:HAS_LOCATION {nature:'simulated'}]->(b);
MATCH (a:SeedConcept {seed_id:'SEED-RISK'}), (b:SeedConcept {seed_id:'SEED-DEVICE'})
MERGE (a)-[r:INVOLVES {nature:'simulated'}]->(b);
MATCH (a:SeedConcept {seed_id:'SEED-DEVICE'}), (b:SeedConcept {seed_id:'SEED-AREA'})
MERGE (a)-[r:LOCATED_IN {nature:'simulated'}]->(b);
MATCH (a:SeedConcept {seed_id:'SEED-WO'}), (b:SeedConcept {seed_id:'SEED-WORK'})
MERGE (a)-[r:AUTHORIZES {nature:'simulated'}]->(b);
MATCH (a:SeedConcept {seed_id:'SEED-WO'}), (b:SeedConcept {seed_id:'SEED-DEVICE'})
MERGE (a)-[r:TARGETS {nature:'simulated'}]->(b);
MATCH (a:SeedConcept {seed_id:'SEED-RISK'}), (b:SeedConcept {seed_id:'SEED-EVIDENCE'})
MERGE (a)-[r:REQUIRES_EVIDENCE {nature:'simulated'}]->(b);
MATCH (a:SeedConcept {seed_id:'SEED-CLAUSE'}), (b:SeedConcept {seed_id:'SEED-RISK'})
MERGE (a)-[r:GOVERNS {nature:'simulated'}]->(b);
MATCH (c:Clause {clause_id:'CL-V1-01'}), (k:SeedConcept {seed_id:'SEED-RISK'})
MERGE (c)-[r:MENTIONS {nature:'simulated'}]->(k);
MATCH (c:Clause {clause_id:'CL-V1-01'}), (k:SeedConcept {seed_id:'SEED-AREA'})
MERGE (c)-[r:MENTIONS {nature:'simulated'}]->(k);
MATCH (c:Clause {clause_id:'CL-V1-01'}), (k:SeedConcept {seed_id:'SEED-EVIDENCE'})
MERGE (c)-[r:MENTIONS {nature:'simulated'}]->(k);
MATCH (c:Clause {clause_id:'CL-V1-02'}), (k:SeedConcept {seed_id:'SEED-DEVICE'})
MERGE (c)-[r:MENTIONS {nature:'simulated'}]->(k);
MATCH (c:Clause {clause_id:'CL-V1-02'}), (k:SeedConcept {seed_id:'SEED-WO'})
MERGE (c)-[r:MENTIONS {nature:'simulated'}]->(k);
MATCH (c:Clause {clause_id:'CL-V1-02'}), (k:SeedConcept {seed_id:'SEED-WORK'})
MERGE (c)-[r:MENTIONS {nature:'simulated'}]->(k);
MATCH (c:Clause {clause_id:'CL-V1-03'}), (k:SeedConcept {seed_id:'SEED-EVIDENCE'})
MERGE (c)-[r:MENTIONS {nature:'simulated'}]->(k);
MATCH (c:Clause {clause_id:'CL-V1-03'}), (k:SeedConcept {seed_id:'SEED-CLAUSE'})
MERGE (c)-[r:MENTIONS {nature:'simulated'}]->(k);
MATCH (c:Clause {clause_id:'CL-V1-03'}), (k:SeedConcept {seed_id:'SEED-WO'})
MERGE (c)-[r:MENTIONS {nature:'simulated'}]->(k);
MATCH (c:Clause {clause_id:'CL-V2-01'}), (k:SeedConcept {seed_id:'SEED-RISK'})
MERGE (c)-[r:MENTIONS {nature:'simulated'}]->(k);
MATCH (c:Clause {clause_id:'CL-V2-01'}), (k:SeedConcept {seed_id:'SEED-AREA'})
MERGE (c)-[r:MENTIONS {nature:'simulated'}]->(k);
MATCH (c:Clause {clause_id:'CL-V2-01'}), (k:SeedConcept {seed_id:'SEED-EVIDENCE'})
MERGE (c)-[r:MENTIONS {nature:'simulated'}]->(k);
MATCH (c:Clause {clause_id:'CL-V2-02'}), (k:SeedConcept {seed_id:'SEED-DEVICE'})
MERGE (c)-[r:MENTIONS {nature:'simulated'}]->(k);
MATCH (c:Clause {clause_id:'CL-V2-02'}), (k:SeedConcept {seed_id:'SEED-WO'})
MERGE (c)-[r:MENTIONS {nature:'simulated'}]->(k);
MATCH (c:Clause {clause_id:'CL-V2-02'}), (k:SeedConcept {seed_id:'SEED-WORK'})
MERGE (c)-[r:MENTIONS {nature:'simulated'}]->(k);
MATCH (c:Clause {clause_id:'CL-V2-03'}), (k:SeedConcept {seed_id:'SEED-EVIDENCE'})
MERGE (c)-[r:MENTIONS {nature:'simulated'}]->(k);
MATCH (c:Clause {clause_id:'CL-V2-03'}), (k:SeedConcept {seed_id:'SEED-CLAUSE'})
MERGE (c)-[r:MENTIONS {nature:'simulated'}]->(k);
MATCH (c:Clause {clause_id:'CL-V2-03'}), (k:SeedConcept {seed_id:'SEED-WO'})
MERGE (c)-[r:MENTIONS {nature:'simulated'}]->(k);

// ---------- 4. IndustryStandard 占位节点（正式来源待团队提供，禁止编造国标号） ----------
MERGE (std:IndustryStandard {standard_id:'IND-STD-PENDING'})
SET std.name='正式行业规范（待接入）', std.source_status='pending_source',
    std.note='方案要求使用正式来源；规范名与条款号须由团队提供，当前为占位，不得称已对齐',
    std.is_simulated=false;

// ---------- 5. ChangeCandidate 候选差异（含原文出处 source_location） ----------
MERGE (cc:ChangeCandidate {candidate_id:'CC-CLAUSE-01'})
SET cc.candidate_type='clause_diff', cc.change_type='modified', cc.clause_no=1,
    cc.v1_text='人员越过划定的安全通道边界即触发告警。', cc.v2_text='人员越过划定的安全通道边界且持续超过 5 秒才触发告警；短暂越界不触发。', cc.source_location='SOP_v1.0.docx 第1条 → SOP_v2.0.docx 第1条',
    cc.reason='新增「持续超过 5 秒」阈值，排除短暂越界误报', cc.status='accepted', cc.is_simulated=true;
MATCH (cc:ChangeCandidate {candidate_id:'CC-CLAUSE-01'}), (c:Clause {clause_id:'CL-V2-01'})
MERGE (cc)-[r:PROPOSES {nature:'simulated'}]->(c);
MATCH (cc:ChangeCandidate {candidate_id:'CC-CLAUSE-01'}), (c:Clause {clause_id:'CL-V1-01'})
MERGE (cc)-[r:DIFF_OF {nature:'simulated'}]->(c);
MERGE (cc:ChangeCandidate {candidate_id:'CC-CLAUSE-03'})
SET cc.candidate_type='clause_diff', cc.change_type='modified', cc.clause_no=3,
    cc.v1_text='告警事件须留存视频片段、设备编号、授权工单与当班记录，供事后复核。', cc.v2_text='告警事件须留存视频片段、设备编号、授权工单与当班记录，供事后复核；本版新增持续时长判定与复核要点。', cc.source_location='SOP_v1.0.docx 第3条 → SOP_v2.0.docx 第3条',
    cc.reason='新增持续时长判定与复核要点', cc.status='accepted', cc.is_simulated=true;
MATCH (cc:ChangeCandidate {candidate_id:'CC-CLAUSE-03'}), (c:Clause {clause_id:'CL-V2-03'})
MERGE (cc)-[r:PROPOSES {nature:'simulated'}]->(c);
MATCH (cc:ChangeCandidate {candidate_id:'CC-CLAUSE-03'}), (c:Clause {clause_id:'CL-V1-03'})
MERGE (cc)-[r:DIFF_OF {nature:'simulated'}]->(c);
MERGE (cc:ChangeCandidate {candidate_id:'CC-STD-01'})
SET cc.candidate_type='standard_mapping', cc.change_type='proposed', cc.clause_no=1,
    cc.v1_text=null, cc.v2_text='人员越过划定的安全通道边界且持续超过 5 秒才触发告警；短暂越界不触发。', cc.source_location='SOP_v2.0.docx 第1条 → 正式行业规范（来源待团队提供）',
    cc.reason='按方案要求建立模拟 SOP 到正式行业规范的映射；正式规范名与条款号待确认，禁止编造', cc.status='pending', cc.is_simulated=true;
MATCH (cc:ChangeCandidate {candidate_id:'CC-STD-01'}), (c:Clause {clause_id:'CL-V2-01'})
MERGE (cc)-[r:PROPOSES {nature:'simulated'}]->(c);

// 规范映射候选 → 占位标准（映射审核状态 pending）
MATCH (cc:ChangeCandidate {candidate_id:'CC-STD-01'}), (std:IndustryStandard {standard_id:'IND-STD-PENDING'})
MERGE (cc)-[r:MAPS_TO {nature:'simulated', status:'pending', note:'正式来源待团队提供，禁止编造'}]->(std);

// ---------- 6. ReviewRecord 审核记录（审核人/时间不编造） ----------
MERGE (rev:ReviewRecord {review_id:'REV-CC-CLAUSE-01'})
SET rev.candidate_id='CC-CLAUSE-01', rev.decision='accepted', rev.reviewer='模拟审核人（课程设计演示）',
    rev.reviewed_at=null, rev.note='演示「审核通过→发布」流程；非真实审核，正式提交前由团队复核签字', rev.source_basis='SOP_v2.0.docx 第1条',
    rev.is_simulated=true;
MATCH (rev:ReviewRecord {review_id:'REV-CC-CLAUSE-01'}), (cc:ChangeCandidate {candidate_id:'CC-CLAUSE-01'})
MERGE (rev)-[r:REVIEWS {nature:'simulated'}]->(cc);
MERGE (rev:ReviewRecord {review_id:'REV-CC-CLAUSE-03'})
SET rev.candidate_id='CC-CLAUSE-03', rev.decision='accepted', rev.reviewer='模拟审核人（课程设计演示）',
    rev.reviewed_at=null, rev.note='演示「审核通过→发布」流程；非真实审核，正式提交前由团队复核签字', rev.source_basis='SOP_v2.0.docx 第3条',
    rev.is_simulated=true;
MATCH (rev:ReviewRecord {review_id:'REV-CC-CLAUSE-03'}), (cc:ChangeCandidate {candidate_id:'CC-CLAUSE-03'})
MERGE (rev)-[r:REVIEWS {nature:'simulated'}]->(cc);
MERGE (rev:ReviewRecord {review_id:'REV-STD-01'})
SET rev.candidate_id='CC-STD-01', rev.decision='pending', rev.reviewer=null,
    rev.reviewed_at=null, rev.note='规范映射审核待办：正式行业规范来源与条款号未提供，不得在演示中称已对齐', rev.source_basis='待团队提供正式行业规范',
    rev.is_simulated=true;
MATCH (rev:ReviewRecord {review_id:'REV-STD-01'}), (cc:ChangeCandidate {candidate_id:'CC-STD-01'})
MERGE (rev)-[r:REVIEWS {nature:'simulated'}]->(cc);

// ---------- 7. ReleaseRecord 两个已发布版本（v1.0 / v2.0） ----------
MERGE (rel:ReleaseRecord {release_id:'REL-V1.0'})
SET rel.version='v1.0', rel.effective_from='2025-01-01', rel.changelog='初始版本：越界即触发告警（模拟档案）',
    rel.status='published', rel.is_simulated=true;
MATCH (rel:ReleaseRecord {release_id:'REL-V1.0'}), (s:SOP {version:'v1.0'})
MERGE (rel)-[r:PUBLISHES {nature:'simulated'}]->(s);
MERGE (rel:ReleaseRecord {release_id:'REL-V2.0'})
SET rel.version='v2.0', rel.effective_from='2026-01-01', rel.changelog='第1条改为越界持续超5秒；第3条新增持续时长判定与复核要点（模拟档案）',
    rel.status='published', rel.is_simulated=true;
MATCH (rel:ReleaseRecord {release_id:'REL-V2.0'}), (s:SOP {version:'v2.0'})
MERGE (rel)-[r:PUBLISHES {nature:'simulated'}]->(s);

// 审核通过的记录 → 关联到 v2.0 发布（演示「审核后发布」）
MATCH (rev:ReviewRecord)-[:REVIEWS]->(cc:ChangeCandidate), (rel:ReleaseRecord {release_id:'REL-V2.0'})
WHERE rev.decision='accepted' AND cc.candidate_type='clause_diff'
MERGE (rev)-[r:APPROVED_IN {nature:'simulated'}]->(rel);

// ---------- 8. 事件/历史事件 → 适用条款（按事发时间动态命中，历史事件查旧版） ----------
// 当前事件事发 2026-03-10 → v2.0 条款；历史事件事发 2025-06-10 → v1.0 条款
MATCH (e:Event), (c:Clause {version:'v2.0'})
WHERE e.occurred_at >= '2026-01-01'
MERGE (e)-[r:APPLIES_CLAUSE {nature:'simulated', basis:'事发时间命中 v2.0'}]->(c);
MATCH (h:HistoricalEvent), (c:Clause {version:'v1.0'})
WHERE h.occurred_at = '2025-06-10'
MERGE (h)-[r:APPLIES_CLAUSE {nature:'simulated', basis:'事发时间命中 v1.0'}]->(c);

// 导入完成。运行 更新流程验证查询.cypher 核对 T2 五项证据与三条展示路径。

// ============================================================================
// 成员 C · T2 增量图谱验证查询（逐条执行，截图作为验收证据）
// Q9-Q16 追加在原 验证查询.cypher（Q1-Q8）之后，编号连续，避免混淆
// ============================================================================

// 查询9：种子本体清单（7 个概念 + 内部关系，验证「种子本体」证据）
MATCH (k:SeedConcept) RETURN k.seed_id, k.name, k.category, k.definition ORDER BY k.seed_id;

// 查询10：条款节点（两版各 3 条，验证「原文出处」可落到条款）
MATCH (s:SOP)-[:HAS_CLAUSE]->(c:Clause)
RETURN s.version AS 版本, c.clause_no AS 条号, c.title AS 标题, c.text AS 条款原文, c.source_file AS 出处
ORDER BY s.version, c.clause_no;

// 查询11：候选差异 + 原文出处（验证「候选差异」证据）
MATCH (cc:ChangeCandidate)
RETURN cc.candidate_id, cc.candidate_type, cc.change_type, cc.clause_no,
       cc.v1_text AS 旧条款原文, cc.v2_text AS 新条款原文, cc.source_location AS 原文出处, cc.status
ORDER BY cc.candidate_id;

// 查询12：审核记录（验证「审核记录」证据；审核人/时间为占位或 null）
MATCH (rev:ReviewRecord)-[:REVIEWS]->(cc:ChangeCandidate)
RETURN rev.review_id, rev.candidate_id, rev.decision, rev.reviewer, rev.reviewed_at, rev.note
ORDER BY rev.review_id;

// 查询13【两个已发布版本】：发布记录 + 变更说明 + 审核通过关联
MATCH (rel:ReleaseRecord)-[:PUBLISHES]->(s:SOP)
OPTIONAL MATCH (rev:ReviewRecord)-[:APPROVED_IN]->(rel)
RETURN rel.release_id, s.version AS 版本, rel.effective_from AS 生效, rel.changelog AS 变更说明,
       collect(rev.review_id) AS 已审核发布记录 ORDER BY s.version;

// 查询14【规范映射审核】：应显示 pending，且标准节点标注「正式来源待接入」
MATCH (cc:ChangeCandidate)-[m:MAPS_TO]->(std:IndustryStandard)
OPTIONAL MATCH (rev:ReviewRecord)-[:REVIEWS]->(cc)
RETURN cc.candidate_id, cc.source_location AS 原文出处, std.standard_id, std.name, std.source_status,
       m.status AS 映射状态, rev.decision AS 审核状态, std.note;

// 查询15【历史事件查旧版 + 当前事件查新版】：经 APPLIES_CLAUSE 命中具体条款
MATCH (n)-[:APPLIES_CLAUSE]->(c:Clause)
WHERE n:Event OR n:HistoricalEvent
RETURN labels(n) AS 类型, n.event_id, n.occurred_at AS 事发时间, c.version AS 命中版本,
       c.clause_no AS 条号, c.text AS 条款原文 ORDER BY n.occurred_at;

// 查询16【T2 五项证据自检】：一次返回全部计数，便于截图核对
MATCH (k:SeedConcept) WITH count(k) AS 种子本体
MATCH (cc:ChangeCandidate) WITH 种子本体, count(cc) AS 候选差异
MATCH (cc2:ChangeCandidate) WHERE cc2.source_location IS NOT NULL
WITH 种子本体, 候选差异, count(cc2) AS 候选含原文出处
MATCH (rev:ReviewRecord) WITH 种子本体, 候选差异, 候选含原文出处, count(rev) AS 审核记录
MATCH (rel:ReleaseRecord) WHERE rel.status='published'
RETURN 种子本体, 候选差异, 候选含原文出处, 审核记录, count(rel) AS 已发布版本;

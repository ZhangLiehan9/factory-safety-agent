MATCH (e:Event {event_id:$event_id})
OPTIONAL MATCH (e)-[:OCCURRED_ON]->(d:Device)
OPTIONAL MATCH (e)-[:HAS_WORK_ORDER]->(w:WorkOrder)
OPTIONAL MATCH (e)-[:HAS_GAP]->(g:EvidenceGap)
OPTIONAL MATCH (e)-[:RELATED_HISTORY]->(h:HistoricalEvent)
OPTIONAL MATCH (h)-[:HAS_RECTIFICATION]->(r:Rectification)
OPTIONAL MATCH (e)-[:GOVERNED_BY]->(s:SOP)
RETURN e.event_id, e.video_file, e.time_range, d.camera_id, d.area_id,
       w.work_order_id, g.gap_type, h.event_id AS 历史事件, r.action AS 整改措施,
       s.version AS SOP版本, s.clause AS 条款;

"""Neo4j 图谱取证：按 event_id 取回原片、工单、历史事件、整改记录与 SOP 版本。

凭据只从环境变量读取（NEO4J_URI / NEO4J_USER / NEO4J_PASSWORD / NEO4J_DATABASE）；
未配置时返回 ``status=not_configured``，不抛异常、不编造记录。
"""
from __future__ import annotations

import os

from .. import config


def query_text():
    return (config.GRAPH_DIR / "event_query.cypher").read_text(encoding="utf-8-sig")


def graph_records(event_id):
    uri = os.environ.get("NEO4J_URI")
    user = os.environ.get("NEO4J_USER")
    password = os.environ.get("NEO4J_PASSWORD")
    if not all((uri, user, password)):
        return {"status": "not_configured", "records": []}
    try:
        from neo4j import READ_ACCESS, GraphDatabase, Query
        with GraphDatabase.driver(uri, auth=(user, password), connection_timeout=5,
                                  connection_acquisition_timeout=5) as driver:
            with driver.session(database=os.environ.get("NEO4J_DATABASE", "neo4j"),
                                default_access_mode=READ_ACCESS) as session:
                records = [record.data() for record in session.run(
                    Query(query_text(), timeout=5), event_id=event_id)]
    except Exception as error:  # 驱动缺失、连不上、查询失败都如实回报
        return {"status": "error", "records": [], "error_type": type(error).__name__}
    return {"status": "ok" if records else "not_found", "records": records}

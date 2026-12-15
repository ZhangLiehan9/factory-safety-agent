"""统一 MCP 服务（Streamable HTTP，挂载于 ``/mcp``）。

工具分两类：
- 正式工具：get_event_evidence / lookup_applicable_rule / get_work_order /
  get_permit / get_session_observation / trace_history / check_rule
- 兼容别名（已弃用，保留一层）：get_event_evidence_d3 / get_session_observation_d4 /
  resolve_referent_d4 / get_session_observation_d6
"""
from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from .. import config
from . import tools as impl

LEGACY_TOOL_NAMES = (
    "get_event_evidence_d3",
    "get_session_observation_d4",
    "resolve_referent_d4",
    "get_session_observation_d6",
)
PRIMARY_TOOL_NAMES = (
    "get_event_evidence",
    "lookup_applicable_rule",
    "get_work_order",
    "get_permit",
    "get_session_observation",
    "trace_history",
    "check_rule",
)


def build_mcp(ctx, name=None, include_legacy=True):
    mcp = FastMCP(name or config.SERVICE_NAME, stateless_http=True, json_response=True)

    @mcp.tool()
    def get_event_evidence(event_id: str) -> dict:
        """按事件 ID 取原片证据（URI、毫秒区间、播放链接）、可见事实与图谱记录。"""
        return impl.get_event_evidence(ctx, event_id)

    @mcp.tool()
    def lookup_applicable_rule(event_type: str, area_id: str, occurred_at: str) -> dict:
        """按事发时刻（含时区）返回适用的 SOP 版本、条款与必查证据。"""
        return impl.lookup_applicable_rule(ctx, event_type, area_id, occurred_at)

    @mcp.tool()
    def get_work_order(device_id: str, area_id: str, occurred_at: str) -> dict:
        """按设备、区域与事发时刻查授权工单（模拟档案）。"""
        return impl.get_work_order(ctx, device_id, area_id, occurred_at)

    @mcp.tool()
    def get_permit(work_order_id: str, area_id: str, occurred_at: str) -> dict:
        """按工单、区域与事发时刻查作业许可（模拟档案）。"""
        return impl.get_permit(ctx, work_order_id, area_id, occurred_at)

    @mcp.tool()
    def get_session_observation(session_id: str) -> dict:
        """读取会话观察：实时研判会话或现场归档会话（含缺证分支）。"""
        return impl.get_session_observation(ctx, session_id)

    @mcp.tool()
    def trace_history(event_id: str) -> dict:
        """按事件 ID 查同类历史事件、整改措施与原片片段（模拟关联）。"""
        return impl.trace_history(ctx, event_id)

    @mcp.tool()
    def check_rule(day: str, area: str, job: str) -> dict:
        """按事发日 YYYY-MM-DD、区域与作业类型返回已发布 SOP 版本与许可补证项。"""
        return impl.check_rule(ctx, day, area, job)

    if include_legacy:
        @mcp.tool()
        def get_event_evidence_d3(event_id: str) -> dict:
            """[已弃用] 请改用 get_event_evidence。"""
            return impl.get_event_evidence_d3(ctx, event_id)

        @mcp.tool()
        def get_session_observation_d4(session_id: str) -> dict:
            """[已弃用] 请改用 get_session_observation。"""
            return impl.get_session_observation_d4(ctx, session_id)

        @mcp.tool()
        def resolve_referent_d4(session_id: str) -> dict:
            """[已弃用] 现场指代解析结果（设备编号、票数、取帧时刻）。"""
            return impl.resolve_referent_d4(ctx, session_id)

        @mcp.tool()
        def get_session_observation_d6(session_id: str) -> dict:
            """[已弃用] 请改用 get_session_observation。"""
            return impl.get_session_observation_d6(ctx, session_id)

    return mcp

"""统一 HTTP 服务：研判对话、历史溯源、SOP 维护、播放与图谱取证共用一个应用。

接口（前缀 ``/api``）：
- ``POST /api/turn`` 一轮研判；``POST /api/ask`` 对话路由（历史类问句走溯源）
- ``GET  /api/frame/{sid}`` 最近一轮关键帧；``POST /api/timing`` 记录浏览器时延
- ``GET  /api/case/{event_id}`` 事件卡；``GET /api/clip/{asset}`` 历史片段
- ``GET  /api/sop/{version}`` SOP 文本；``POST /api/review`` 版本比较/审核
- ``GET  /api/versions`` 审核与版本回归；``GET /api/health`` 健康检查
- ``GET  /play`` 原片播放页；``GET /videos/{path}`` 原片文件（支持 Range）
- ``/mcp`` 挂载 MCP 工具服务
"""
from __future__ import annotations

import contextlib
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, PlainTextResponse

from .. import config
from ..history.trace import video_for_asset
from ..rules import rule_summary
from .context import Context
from .files import serve_file

WEB_DIR = Path(__file__).resolve().parent.parent / "web"
REGRESSION_DAYS = ("2025-06-10", "2026-03-10", "2026-04-10")


def _normalize_version(value):
    text = str(value).strip()
    if text.isdigit():
        return "v{}.0".format(text)
    if text.startswith("v") and "." not in text and text[1:].isdigit():
        return "v{}.0".format(text[1:])
    return text


def create_app(ctx=None, include_mcp=True):
    ctx = ctx or Context()
    app = FastAPI(title=config.SERVICE_NAME)
    app.add_middleware(TrustedHostMiddleware,
                       allowed_hosts=["localhost", "127.0.0.1", "testserver"])
    app.state.context = ctx

    @app.get("/")
    def index():
        return FileResponse(WEB_DIR / "index.html")

    @app.get("/play")
    def play_page():
        return FileResponse(WEB_DIR / "player.html")

    @app.get("/api/health")
    def health():
        return {"status": "ok", "service": config.SERVICE_NAME,
                "events": len(ctx.cards), "versions": ctx.archive.sop_versions()}

    # ---------------- 研判与对话 ----------------
    @app.post("/api/turn")
    def turn(data: dict):
        return ctx.review.turn(data)

    @app.post("/api/ask")
    def ask(data: dict):
        return ctx.review.ask(data)

    @app.get("/api/frame/{sid}")
    def latest_frame(sid: str):
        path = ctx.review.latest_frame(sid)
        if path is None:
            raise HTTPException(404, "该会话没有关键帧")
        return FileResponse(path)

    @app.post("/api/timing")
    def timing(data: dict):
        return ctx.review.timing(data)

    # ---------------- 事件卡、片段与播放 ----------------
    @app.get("/api/case/{event_id}")
    def event_card(event_id: str):
        return ctx.cards.get(event_id, {"status": "not_found"})

    @app.get("/api/clip/{asset}")
    def clip(asset: str, request: Request):
        path = video_for_asset(asset)
        if path is None:
            raise HTTPException(404, "缺失原片")
        return serve_file(path, request)

    @app.get("/videos/{relative:path}")
    def original_video(relative: str, request: Request):
        root = config.DATASET_ROOT.resolve()
        target = (root / relative).resolve()
        try:
            target.relative_to(root)
        except ValueError:
            raise HTTPException(404, "原片不存在")
        if target.suffix.lower() != ".mp4":
            raise HTTPException(404, "仅提供 mp4 原片")
        return serve_file(target, request)

    # ---------------- SOP 与版本 ----------------
    @app.get("/api/sop/{version}")
    def sop_document(version: str):
        normalized = _normalize_version(version)
        if normalized not in ctx.archive.sop_versions():
            raise HTTPException(404, "无此 SOP 版本")
        path = config.KNOWLEDGE_BASE_DIR / "SOP_{}.md".format(normalized)
        text = (path.read_text(encoding="utf-8-sig") if path.is_file()
                else ctx.archive.sop_document(normalized))
        return PlainTextResponse(text, media_type="text/markdown; charset=utf-8")

    @app.post("/api/review")
    def review(data: dict):
        document = data.get("document") or ""
        if not data.get("decision"):
            return ctx.releases.compare(document)
        try:
            return ctx.releases.review(document, data.get("decision"),
                                       data.get("actor", ""), data.get("reason", ""))
        except ValueError as error:
            raise HTTPException(409, str(error))

    @app.get("/api/versions")
    def versions():
        published = ctx.releases.published()
        return {
            "audit": ctx.releases.audit(),
            "regression": [rule_summary(day, "AREA-A", "检修", v3_published=published)
                           for day in REGRESSION_DAYS],
        }

    if include_mcp:
        from .mcp_server import build_mcp
        mcp = build_mcp(ctx)

        @contextlib.asynccontextmanager
        async def lifespan(application):
            async with mcp.session_manager.run():
                yield

        app.router.lifespan_context = lifespan
        app.mount("/", mcp.streamable_http_app())

    return app

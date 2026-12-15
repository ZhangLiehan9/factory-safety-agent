"""命令行入口：``python -m safety_agent <command>`` 或安装后的 ``safety-agent``。

子命令：
    serve      启动统一服务（HTTP API + MCP + 播放页）
    build      构建流水线：视频清单 → 事件真源 → 关键帧与回放片段
    play       按 event_id 查看/导出原片证据（透传 media.play）
    views      机位视角分组与交叉校验（透传 media.views）
    inventory  仅重建视频清单（透传 media.inventory）
    events     仅重建事件（透传 events.build）
"""
from __future__ import annotations

import argparse
import sys

from . import config


def _cmd_serve(argv):
    from .service.http_app import create_app

    parser = argparse.ArgumentParser(prog="safety-agent serve")
    parser.add_argument("--host", default=config.SERVICE_HOST)
    parser.add_argument("--port", type=int, default=config.SERVICE_PORT)
    args = parser.parse_args(argv)
    config.ensure_runtime_dirs()
    import uvicorn

    uvicorn.run(create_app(), host=args.host, port=args.port)
    return 0


def _cmd_build(argv):
    from . import pipeline

    parser = argparse.ArgumentParser(prog="safety-agent build")
    parser.add_argument("--root", default=str(config.DATASET_ROOT))
    parser.add_argument("--splits", default=",".join(config.SPLITS))
    parser.add_argument("--limit", type=int)
    parser.add_argument("--sha256", action="store_true")
    args = parser.parse_args(argv)
    splits = [item.strip() for item in args.splits.split(",") if item.strip()]
    try:
        result = pipeline.build(root=args.root, splits=splits, limit=args.limit,
                                do_sha256=args.sha256)
    except RuntimeError as error:
        print("错误:", error)
        return 2
    return 0 if not (result["problems"] or result["clip_problems"]) else 1


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    command, rest = argv[0], argv[1:]
    if command == "serve":
        return _cmd_serve(rest)
    if command == "build":
        return _cmd_build(rest)
    if command == "play":
        from .media import play
        return play.main(rest)
    if command == "views":
        from .media import views
        return views.main(rest)
    if command == "inventory":
        from .media import inventory
        return inventory.main(rest)
    if command == "events":
        from .events import build
        return build.main(rest)
    print("未知子命令: {}（可用: serve/build/play/views/inventory/events）".format(command))
    return 2


if __name__ == "__main__":
    sys.exit(main())

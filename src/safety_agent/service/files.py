"""视频与文件响应：支持 HTTP Range 的分块下发。"""
from __future__ import annotations

import re
from pathlib import Path

from fastapi import HTTPException
from fastapi.responses import FileResponse, StreamingResponse

RANGE_RE = re.compile(r"bytes=(\d*)-(\d*)")
CHUNK = 64 * 1024


def _iter_range(path, start, end):
    remaining = end - start + 1
    with open(path, "rb") as handle:
        handle.seek(start)
        while remaining > 0:
            data = handle.read(min(CHUNK, remaining))
            if not data:
                break
            remaining -= len(data)
            yield data


def serve_file(path, request):
    """返回文件响应；带 Range 头时返回 206 分块内容。"""
    path = Path(path)
    if not path.is_file():
        raise HTTPException(404, "文件不存在")
    size = path.stat().st_size or 1
    media = "video/mp4" if path.suffix.lower() == ".mp4" else "application/octet-stream"
    requested = (request.headers.get("range") or "").strip()
    if not requested:
        return FileResponse(path, media_type=media)
    match = RANGE_RE.fullmatch(requested)
    if not match or not (match.group(1) or match.group(2)):
        raise HTTPException(416, "Range 不合法")
    if match.group(1):
        start = int(match.group(1))
        end = int(match.group(2)) if match.group(2) else size - 1
    else:
        end = size - 1
        start = max(0, size - int(match.group(2)))
    end = min(end, size - 1)
    if start > end:
        raise HTTPException(416, "Range 超出范围")
    headers = {
        "Content-Range": "bytes {}-{}/{}".format(start, end, size),
        "Accept-Ranges": "bytes",
        "Content-Length": str(end - start + 1),
    }
    return StreamingResponse(_iter_range(path, start, end), status_code=206,
                             media_type=media, headers=headers)

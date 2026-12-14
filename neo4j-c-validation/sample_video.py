import os
import re
import shutil
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(os.environ.get("SAFE_TEST_ROOT",
                        Path(__file__).resolve().parent.parent / "datasets"
                        / "Video Dataset for Safe and Unsafe Behaviours"
                        / "Safe and Unsafe Behaviours Dataset"))
VIDEOS = {
    "/test/0_safe_walkway_violation/0_te21.mp4": ROOT / "test/0_safe_walkway_violation/0_te21.mp4",
    "/test/0_safe_walkway_violation/0_te23.mp4": ROOT / "test/0_safe_walkway_violation/0_te23.mp4",
    "/test/0_safe_walkway_violation/0_te29.mp4": ROOT / "test/0_safe_walkway_violation/0_te29.mp4",
    "/test/4_safe_walkway/4_te5.mp4": ROOT / "test/4_safe_walkway/4_te5.mp4",
}

class Handler(BaseHTTPRequestHandler):
    def do_HEAD(self):
        self.serve_video(False)

    def do_GET(self):
        if self.path.split("?", 1)[0] == "/play":
            content = Path(__file__).with_name("sample_player.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)
            return
        self.serve_video(True)

    def serve_video(self, body):
        source = VIDEOS.get(self.path)
        if source is None or not source.is_file():
            self.send_error(404)
            return
        with source.open("rb") as video:
            size = source.stat().st_size
            start, end = 0, size - 1
            requested = self.headers.get("Range")
            if requested:
                match = re.fullmatch(r"bytes=(\d*)-(\d*)", requested)
                if match and match[1]:
                    start = int(match[1])
                    if match[2]:
                        end = min(end, int(match[2]))
                elif match and match[2]:
                    start = max(0, size - int(match[2]))
                if not match or not any(match.groups()) or not 0 <= start <= end:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
            self.send_response(206 if requested else 200)
            self.send_header("Content-Type", "video/mp4")
            self.send_header("Accept-Ranges", "bytes")
            remaining = end - start + 1
            self.send_header("Content-Length", str(remaining))
            if requested:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.end_headers()
            if body:
                video.seek(start)
                try:
                    while remaining:
                        data = video.read(min(65536, remaining))
                        if not data:
                            break
                        self.wfile.write(data)
                        remaining -= len(data)
                except (BrokenPipeError, ConnectionResetError):
                    pass

ThreadingHTTPServer(("127.0.0.1", 18084), Handler).serve_forever()

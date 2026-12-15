"""会话仓库：实时研判会话（内存）与现场归档会话（data/sessions/*.json）。

实时会话来自 ``/api/turn`` 的多轮问答；现场归档会话是现场自录验收留下的
会话观察（含缺音频/缺画面两条缺证分支），供智能体按会话号查询。
"""
from __future__ import annotations

import json
from pathlib import Path

from .. import config


class SessionStore:
    def __init__(self, sessions_dir=None):
        self.dir = Path(sessions_dir) if sessions_dir else config.SESSIONS_DIR
        self.live = {}
        self._archived = None

    def archived(self):
        if self._archived is None:
            self._archived = {}
            if self.dir.is_dir():
                for path in sorted(self.dir.glob("*.json")):
                    try:
                        payload = json.loads(path.read_text(encoding="utf-8"))
                    except (ValueError, OSError):
                        continue
                    session = payload.get("session") or {}
                    session_id = session.get("session_id")
                    if session_id:
                        self._archived[session_id] = session
        return self._archived

    def observation(self, session_id):
        """统一会话观察：先查实时会话，再查现场归档会话。"""
        if session_id in self.live:
            return {"status": "ok", "source": "live",
                    "session": self.live[session_id], "evidence": []}
        session = self.archived().get(session_id)
        if session is None:
            return {"status": "not_found", "source": None, "session": {}, "evidence": []}
        status = session.get("status", "ok")
        evidence = []
        if status != "review_required" and session.get("frame"):
            evidence = [{"position": session["frame"],
                         "frame_seconds": session.get("frame_actual_seconds")}]
        return {"status": status, "source": "archive",
                "session": session, "evidence": evidence}

    def referent(self, session_id):
        """现场指代解析结果（设备编号、票数、取帧时刻、盖板推断）。"""
        session = self.archived().get(session_id)
        if session is None:
            return {"status": "not_found", "facts": {}, "evidence": []}
        if session.get("status") == "review_required":
            return {"status": "review_required", "facts": session, "evidence": []}
        referent = session.get("referent") or {}
        return {
            "status": "ok",
            "facts": {
                "session_id": session.get("session_id"),
                "device_id": referent.get("device_id"),
                "method": referent.get("method"),
                "votes": referent.get("votes"),
                "frame_seconds": session.get("frame_actual_seconds"),
                "cover_state": session.get("cover_state"),
            },
            "evidence": [{"position": session.get("frame"),
                          "frame_seconds": session.get("frame_actual_seconds")}],
        }

"""现场研判服务：两轮追问、画面可判读性、缺证分支与取帧。

- ``turn``：一轮研判（原片帧或摄像头画面 + 文本/语音转写），返回事件卡、缺失项与回复；
- ``ask``：对话路由——历史类问句走历史溯源，其余走现场研判；
- ``timing``：记录浏览器端的转写/响应/首音时刻，用于交互时延统计。
"""
from __future__ import annotations

import base64
import json
import re
import time
import uuid

import cv2
import numpy as np
from fastapi import HTTPException

from .. import config
from ..archive import Archive, Releases
from ..events.cards import build_cards
from ..events.store import EventStore
from ..history import trace as history_trace
from ..media import uri as media_uri
from ..rules import channel_rule
from .judge import judgeable
from .sessions import SessionStore

ALIASES = {"DEVＡ01": "DEV-A01", "DEVA01": "DEV-A01", "A01设备": "DEV-A01", "A01号机": "DEV-A01"}
DIGITS = str.maketrans("零一二三四五六七八九〇", "01234567890")
HISTORY_KEYWORDS = ("以前", "历史", "整改", "类似", "上次")
TURN_FIELDS = ("event", "text", "start", "at", "end", "mode")

DEVICE_TARGET_RE = re.compile(r"DEV[A-Z]\d+|[A-Z]\d+设备|[A-Z]\d+号机")
WORK_ORDER_RE = re.compile(r"(?:WO|工单(?:编号)?(?:是|为)?)(\d+)")


class ReviewService:
    def __init__(self, store=None, archive=None, releases=None, cards=None, sessions=None):
        self.events = store or EventStore()
        self.archive = archive or Archive()
        self.releases = releases or Releases(self.archive)
        self.cards = cards if cards is not None else build_cards(self.events, self.archive)
        self.sessions = sessions or SessionStore()
        self.main_event = self.events.default_event_id()

    # ---------------- 帧与判定 ----------------
    def frame(self, data):
        """取当前轮的画面：摄像头图片优先，其次原片 replay（仅主案例绑定原片）。"""
        if data.get("image"):
            try:
                raw = base64.b64decode(data["image"], validate=True)
            except Exception:
                raise HTTPException(422, "图像数据无法解码")
            image = cv2.imdecode(np.frombuffer(raw, np.uint8), 1)
            return image, "camera", None
        event = self.events.get(data.get("event"))
        if (data.get("source") != "replay" or event is None
                or event["event_id"] != self.main_event):
            return None, "missing", None
        resolved = media_uri.resolve_uri(event["video_uri"])
        if not resolved["ok"]:
            return None, "missing", None
        capture = cv2.VideoCapture(resolved["abs_path"])
        try:
            ms = int(data["ms"])
            start_ms = round(float(event["start_time"]) * 1000)
            end_ms = round(float(event["end_time"]) * 1000)
            if not start_ms <= ms <= end_ms:
                raise HTTPException(422, "原片时间超出事件区间")
            capture.set(cv2.CAP_PROP_POS_MSEC, ms)
            ok, image = capture.read()
            actual = capture.get(cv2.CAP_PROP_POS_MSEC)
            for _ in range(60):
                if not ok or actual >= ms - 20:
                    break
                ok, image = capture.read()
                actual = capture.get(cv2.CAP_PROP_POS_MSEC)
            if not ok or abs(actual - ms) > 100:
                return None, "missing", None
            return image, "replay", actual
        finally:
            capture.release()

    def assess(self, data, previous):
        event_id = data["event"]
        card = self.cards[event_id]
        text = (data.get("text") or "").strip()
        image, source, ms = self.frame(data)
        missing = list(card["pending"])
        notes = []
        if image is None:
            notes.append("画面不可用，请补拍。")
            missing.append("clear_frame")
        else:
            ok, reason = judgeable(image)
            if not ok:
                notes.append("{}，请补拍。".format(reason))
                missing.append("clear_frame")
        if source == "camera":
            notes.append("摄像头画面与事件的对应关系须人工确认。")
            missing.append("verify_camera_target")
        if not text:
            notes.append("没有听清，请重复。")
            missing.append("speech")
        norm = re.sub(r"[\s\-，。]", "", text.upper()).translate(DIGITS)
        if ("那台" in text or "旁边" in text or "另" in text
                or any(x not in ALIASES for x in DEVICE_TARGET_RE.findall(norm))
                or (event_id != self.main_event and any(x in norm for x in ALIASES))):
            missing.append("target")
            notes.append("请确认设备和机位，未切换事件。")
        ids = WORK_ORDER_RE.findall(norm)
        order = card.get("work_order_id")
        if ids or "工单" in text:
            if not ids or not order or set(ids) != {order.replace("-", "")[2:]} or "target" in missing:
                missing.append("order_check")
                notes.append("工单未能与当前事件匹配，请核对完整编号。")
            else:
                notes.append("编号与模拟工单一致，授权窗口为3月10日8至10时。缺少准确事发时刻，不能确认授权有效。")
                missing.append("event_time")
        elif previous and "order_check" in previous["missing"]:
            missing.append("order_check")
        notes.append(self._closing_note(event_id, card))
        return image, dict(
            source=source,
            original_ms=ms,
            missing=missing,
            reply="".join(notes) + "待人工复核。",
            card=card,
            rule=channel_rule(config.SIMULATION_DATE),
            simulation_date=config.SIMULATION_DATE,
        )

    def _closing_note(self, event_id, card):
        if event_id == self.main_event:
            return "原片显示人员沿绿色通道行走。模拟规程要求确认越界超过5秒，请复核连续画面。"
        if "authorization_work_order" in card["pending"]:
            return "尚缺本事件授权工单，请提供可核验记录。"
        if "judgeable_video" in card["pending"]:
            return "本事件画面目标不可判读，请补拍或提供清晰画面。"
        if card["status"] == "no_alert":
            return "原片为同机位安全反例，未见越界，无需告警；请复核。"
        return "尚缺本事件授权工单，请提供可核验记录。"

    # ---------------- 会话与审计 ----------------
    def _audit_path(self):
        return config.RUNS_DIR / "audit.jsonl"

    def save_audit(self, record):
        config.RUNS_DIR.mkdir(parents=True, exist_ok=True)
        with self._audit_path().open("a", encoding="utf-8") as f:
            print(json.dumps(record, ensure_ascii=False), file=f)

    def _save_frame(self, sid, turn, image):
        config.RUNS_DIR.mkdir(parents=True, exist_ok=True)
        name = "{}-{}.jpg".format(sid, turn)
        (config.RUNS_DIR / name).write_bytes(cv2.imencode(".jpg", image)[1].tobytes())
        return name

    def turn(self, data):
        start = time.perf_counter()
        sid = data.get("sid") or uuid.uuid4().hex
        previous = self.sessions.live.get(sid)
        if (data.get("event") not in self.cards
                or (data.get("sid") and (not previous or previous["event"] != data["event"]))):
            raise HTTPException(409, "事件或会话无效，请新建会话")
        if not float(data["start"]) <= float(data["at"]) <= float(data["end"]):
            raise HTTPException(422, "关键帧不在采集窗口内")
        image, result = self.assess(data, previous)
        turn_no = previous["turn"] + 1 if previous else 1
        record = {key: data.get(key) for key in TURN_FIELDS}
        record.update(result, sid=sid, turn=turn_no)
        if image is not None:
            record["frame"] = self._save_frame(sid, turn_no, image)
        record["processing_ms"] = round((time.perf_counter() - start) * 1000, 2)
        self.save_audit(record)
        self.sessions.live[sid] = record
        return record

    def ask(self, data):
        """对话路由：历史类问句查整改记录，其余按现场研判处理。"""
        question = data.get("text", "")
        sid = data.get("sid")
        event_id = data.get("event")
        wants_history = any(word in question for word in HISTORY_KEYWORDS)
        if sid and (sid not in self.sessions.live
                    or self.sessions.live[sid]["event"] != event_id):
            raise HTTPException(409, "对象变更，请重新选择")
        if event_id not in self.cards:
            raise HTTPException(404, "无事件")
        if wants_history:
            if not sid:
                raise HTTPException(409, "请先提交当前事件")
            item = self.sessions.live[sid]
            history = self.trace_history(event_id)
            reply = history.get("error") or "模拟关联。" + "。".join(
                x["id"] + " " + x["kind"] + " " + x["action"] for x in history["items"])
            result = dict(item, turn=item["turn"] + 1, text=question,
                          reply=reply, history=history, route="历史溯源")
            result.update({key: data[key] for key in ("start", "end", "at", "mode")})
            result.update(source="history", original_ms=None)
            result.pop("frame", None)
            self.sessions.live[sid] = result
        else:
            result = self.turn(data)
            result["route"] = "巡检" if ("巡检" in question or not sid) else "现场研判"
        self.save_audit(dict(route=result["route"], event=event_id, sid=result["sid"],
                             question=question, reply=result["reply"]))
        return result

    def trace_history(self, event_id):
        return history_trace.trace(event_id, self.archive, self.cards, self.events)

    def timing(self, data):
        if data.get("sid") not in self.sessions.live:
            raise HTTPException(404, "会话不存在")
        self.save_audit({"timing": data})
        return {"ok": True}

    def latest_frame(self, sid):
        name = (self.sessions.live.get(sid) or {}).get("frame")
        if not name:
            return None
        path = config.RUNS_DIR / name
        return path if path.is_file() else None


def default_service():
    return ReviewService()

"""事件真源存储：读取 data/events/events.json（唯一真源）。"""
from __future__ import annotations

import json
from pathlib import Path

from .. import config
from .model import validate_payload


class EventStore:
    def __init__(self, path=None):
        self.path = Path(path) if path else config.EVENTS_JSON
        self._payload = None

    @property
    def payload(self):
        if self._payload is None:
            with open(self.path, encoding="utf-8") as f:
                self._payload = json.load(f)
        return self._payload

    @property
    def events(self):
        return list(self.payload.get("events") or [])

    def get(self, event_id):
        for event in self.events:
            if event.get("event_id") == event_id:
                return event
        return None

    def by_asset(self, asset_id):
        for event in self.events:
            if event.get("asset_id") == asset_id:
                return event
        return None

    def by_original_sample(self, sample_id):
        for event in self.events:
            if event.get("original_sample_id") == sample_id:
                return event
        return None

    def validate(self):
        return validate_payload(self.payload)

    def default_event_id(self):
        """主案例（正例中带授权工单的第一条）。"""
        for event in self.events:
            if event.get("sample_role") == "positive":
                return event["event_id"]
        return self.events[0]["event_id"] if self.events else None

"""服务上下文：把事件真源、模拟档案、发布状态与会话仓库组装在一起。"""
from __future__ import annotations

from ..archive import Archive, Releases
from ..events.cards import build_cards
from ..events.store import EventStore
from ..review.service import ReviewService
from ..review.sessions import SessionStore


class Context:
    def __init__(self, events=None, archive=None, releases=None, cards=None,
                 sessions=None, state_dir=None):
        self.events = events or EventStore()
        self.archive = archive or Archive()
        self.releases = releases or Releases(self.archive, state_dir)
        self.sessions = sessions or SessionStore()
        self.cards = cards if cards is not None else build_cards(self.events, self.archive)
        self.review = ReviewService(self.events, self.archive, self.releases,
                                    self.cards, self.sessions)

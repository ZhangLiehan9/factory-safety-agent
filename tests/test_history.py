from safety_agent.archive import Archive
from safety_agent.events.cards import build_cards
from safety_agent.events.store import EventStore
from safety_agent.history.trace import trace, video_for_asset


def context():
    store = EventStore()
    archive = Archive()
    return store, archive, build_cards(store, archive)


def test_trace_lists_history_items_sorted_by_asset():
    store, archive, cards = context()
    result = trace("EVT-0_te21-001", archive, cards, store)
    ids = [item["id"] for item in result["items"]]
    assert ids == ["EVT-H01", "EVT-H04", "EVT-H03"]
    assert result["notice"].startswith("模拟关联")
    for item in result["items"]:
        assert item["device"] == "DEV-A01"
        assert item["path"][0] == "EVT-0_te21-001"
        assert "/api/clip/" in item["local_playback"]
        assert isinstance(item["available"], bool)


def test_trace_for_second_device():
    store, archive, cards = context()
    result = trace("EVT-0_te23-001", archive, cards, store)
    assert [item["id"] for item in result["items"]] == ["EVT-H02"]
    assert result["items"][0]["device"] == "DEV-A02"


def test_trace_unknown_event_reports_missing_mapping():
    store, archive, cards = context()
    result = trace("EVT-NOT-FOUND-001", archive, cards, store)
    assert result["items"] == []
    assert "缺少设备映射" in result["error"]


def test_trace_handles_archive_failure():
    store, archive, cards = context()

    class Broken(Archive):
        def history_rows(self):
            raise OSError("disk gone")

    result = trace("EVT-0_te21-001", Broken(), cards, store)
    assert result["items"] == []
    assert "不可用" in result["error"]


def test_video_lookup_validates_asset_pattern():
    assert video_for_asset("not-an-asset") is None
    assert video_for_asset("0_te") is None
    assert video_for_asset("2_te12") is None  # 只覆盖通道类 0_/4_ 原片

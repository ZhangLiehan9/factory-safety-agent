from safety_agent.archive import Archive
from safety_agent.events.cards import build_cards, pending_for
from safety_agent.events.model import validate_event, validate_payload
from safety_agent.events.store import EventStore


def test_event_source_is_valid_and_unique():
    store = EventStore()
    problems, events = validate_payload(store.payload)
    assert problems == []
    ids = [event["event_id"] for event in events]
    assert len(ids) == len(set(ids)) == 6
    assert all(event_id.startswith("EVT-") for event_id in ids)


def test_validate_event_flags_bad_fields():
    event = {"event_id": "X-1", "asset_id": "A", "video_uri": "http://x",
             "start_time": 3, "end_time": 1, "time_base": "original_video",
             "evidence_status": "weird", "event_type": "walkway_violation",
             "sample_role": "positive"}
    problems = validate_event(event)
    assert any("前缀" in item for item in problems)
    assert any("协议" in item for item in problems)
    assert any("区间" in item for item in problems)
    assert any("evidence_status" in item for item in problems)


def test_store_lookup_by_event_and_asset():
    store = EventStore()
    event = store.get("EVT-0_te21-001")
    assert event is not None and event["asset_id"] == "VID-SAFE-0_te21"
    assert store.by_asset("VID-SAFE-0_te21")["event_id"] == "EVT-0_te21-001"
    assert store.get("EVT-NOT-FOUND-001") is None
    assert store.default_event_id() == "EVT-0_te21-001"


def test_cards_are_derived_from_events_and_archive():
    store = EventStore()
    archive = Archive()
    cards = build_cards(store, archive)

    main = cards["EVT-0_te21-001"]
    assert main["status"] == "review_required"
    assert main["pending"] == ["confirmed_crossing", "confirmed_crossing_duration"]
    assert main["work_order_id"] == "WO-20260310-01"
    assert main["device_id"] == "DEV-A01"
    assert main["rule"]["version"] == "v2.0" and main["rule"]["original"] == "SOP_v2.0.docx"
    assert "/play?uri=" in main["evidence"]["playback_url"]
    assert main["evidence"]["start_ms"] == 1000 and main["evidence"]["end_ms"] == 8500

    gap = cards["EVT-0_te23-001"]
    assert gap["pending"] == ["authorization_work_order"]
    assert gap["work_order_id"] is None

    safe = cards["EVT-4_te5-001"]
    assert safe["status"] == "no_alert" and safe["pending"] == []

    insufficient = cards["EVT-0_te29-001"]
    assert insufficient["pending"] == ["judgeable_video"]


def test_pending_policy_is_explicit():
    assert pending_for({"sample_role": "similar_negative"}, {"work_order_id": "WO"}) == []
    assert pending_for({"sample_role": "insufficient"}, None) == ["judgeable_video"]
    assert pending_for({"sample_role": "positive"}, None) == ["authorization_work_order"]

import os

import pytest

from safety_agent import config
from safety_agent.media import decode, uri, views

SAMPLE = os.path.join(str(config.DATASET_ROOT), "test", "0_safe_walkway_violation",
                      "0_te21.mp4")
needs_video = pytest.mark.skipif(
    not os.path.isfile(SAMPLE), reason="缺少数据集样例 0_te21.mp4")


def test_uri_roundtrip_plain():
    root = os.path.abspath(os.sep + "data")
    rel = "test/0_safe_walkway_violation/0_te21.mp4"
    assert uri.to_uri(os.path.join(root, *rel.split("/")), root) == "saferaw://" + rel


def test_uri_encodes_spaces_in_dir_name():
    root = os.path.abspath(os.sep + "data")
    rel = "test/2_opened_panel cover/2_te12.mp4"
    encoded = uri.to_uri(os.path.join(root, *rel.split("/")), root)
    assert " " not in encoded
    assert encoded.endswith("2_opened_panel%20cover/2_te12.mp4")


def test_to_rel_rejects_paths_outside_root():
    root = os.path.abspath(os.sep + "data")
    with pytest.raises(ValueError):
        uri.to_rel(os.path.join(os.path.dirname(root), "other.mp4"), root)


def test_resolve_invalid_uri_returns_error_not_raises():
    result = uri.resolve_uri("file:///etc/passwd")
    assert result["ok"] is False
    assert result["error"] == "invalid_uri"


def test_resolve_missing_file_returns_not_found(tmp_path):
    missing = "{}://test/0_safe_walkway_violation/none.mp4".format(config.URI_SCHEME)
    result = uri.resolve_uri(missing, str(tmp_path))
    assert result["ok"] is False
    assert result["error"] == "not_found"


def test_resolve_ok(tmp_path):
    folder = tmp_path / "test" / "0_safe_walkway_violation"
    folder.mkdir(parents=True)
    target = folder / "a.mp4"
    target.write_bytes(b"x")
    link = uri.to_uri(str(target), str(tmp_path))
    result = uri.resolve_uri(link, str(tmp_path))
    assert result["ok"] is True
    assert result["abs_path"] == str(target)


@needs_video
def test_probe_reports_decodable_and_effective_fps():
    record = decode.probe(SAMPLE)
    assert record["decodable"] is True
    assert record["width"] == 1920 and record["height"] == 1080
    assert record["duration"] == pytest.approx(10.45, abs=0.1)
    # 有效帧率必须与 帧数/时长 一致，不能沿用标称帧率
    assert record["effective_fps"] == pytest.approx(
        record["nb_frames"] / record["duration"], abs=1e-3)


@needs_video
def test_grab_frames_hits_requested_times():
    record = decode.probe(SAMPLE)
    times = [1.0, 5.0, 9.0]
    got = decode.grab_frames(SAMPLE, times, record["effective_fps"])
    assert [item["status"] for item in got] == ["ok"] * 3
    for item, requested in zip(got, times):
        assert abs(item["actual_time"] - requested) <= 1.0 / record["effective_fps"] + 1e-6


@needs_video
def test_grab_frames_near_end_still_returns_a_frame():
    record = decode.probe(SAMPLE)
    got = decode.grab_frames(SAMPLE, [record["duration"] - 0.05], record["effective_fps"])
    assert got[0]["frame"] is not None
    assert got[0]["status"] in ("ok", "clamped")


@needs_video
def test_extract_clip_is_frame_accurate(tmp_path):
    import cv2

    record = decode.probe(SAMPLE)
    out = tmp_path / "clip.mp4"
    start, end = 2.0, 6.0
    result = decode.extract_clip(SAMPLE, start, end, str(out), record["effective_fps"])
    assert result["ok"] is True
    assert result["offset_from_original"] == pytest.approx(start, abs=1e-3)
    capture = cv2.VideoCapture(str(out))
    fps = capture.get(cv2.CAP_PROP_FPS)
    actual = int(capture.get(cv2.CAP_PROP_FRAME_COUNT)) / fps
    capture.release()
    assert actual == pytest.approx(end - start,
                                   abs=1.5 / record["effective_fps"] + 0.05)


def asset(sample_id, label_dir="0_safe_walkway_violation"):
    return {"asset_id": "VID-SAFE-{}".format(sample_id), "label_dir": label_dir}


@pytest.mark.parametrize("sample_id,expected", [
    ("0_te21", ("V4", "CAM-A01", "AREA-A", "DEV-A01")),
    ("4_te5", ("V4", "CAM-A01", "AREA-A", "DEV-A01")),
    ("4_te6", ("V4", "CAM-A01", "AREA-A", "DEV-A01")),
    ("0_te23", ("V2", "CAM-A02", "AREA-A", "DEV-A02")),
    ("0_te29", ("V3", "CAM-A03", "AREA-A", "DEV-A03")),
    ("0_te16", ("V3", "CAM-A03", "AREA-A", "DEV-A03")),
])
def test_main_case_camera_assignment(sample_id, expected):
    """6 条主案例的机位必须与档案映射表一致。"""
    label_dir = "4_safe_walkway" if sample_id.startswith("4_") else "0_safe_walkway_violation"
    cam = views.resolve_camera(asset(sample_id, label_dir))
    assert (cam["view_group"], cam["camera_id"], cam["area_id"], cam["device_id"]) == expected
    assert cam["source"] == "camera_map.json:view"


def test_view_without_camera_keeps_unknown_and_area():
    cam = views.resolve_camera(asset("0_te1"))
    assert cam["view_group"] == "V1"
    assert cam["camera_id"] == "CAM-UNKNOWN"
    assert cam["area_id"] == "AREA-A"
    assert cam["status"] == "view_without_camera"


def test_panel_label_dir_uses_explicit_mapping():
    cam = views.resolve_camera(asset("2_te12", "2_opened_panel cover"))
    assert cam["camera_id"] == "CAM-B01"
    assert cam["area_id"] == "AREA-B"
    assert cam["source"] == "camera_map.json:label_dir"


def test_unregistered_asset_is_unassigned_with_note():
    cam = views.resolve_camera(asset("4_te19", "4_safe_walkway"))
    assert cam["camera_id"] == "CAM-UNKNOWN"
    assert cam["source"] == "unassigned"
    assert cam["note"]


def test_label_groups_is_stable_and_size_ordered():
    groups = [[5], [0, 1, 2], [3, 4]]
    ids = ["a", "b", "c", "d", "e", "f"]
    labeled = views.label_groups(groups, ids)
    assert list(labeled) == ["V1", "V2", "V3"]
    assert labeled["V1"] == ["a", "b", "c"]
    assert labeled["V2"] == ["d", "e"]
    assert labeled["V3"] == ["f"]

import pytest

from video_pipeline import views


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
    """6 条主案例的机位必须与 C 侧映射表一致。"""
    cam = views.resolve_camera(asset(sample_id, "4_safe_walkway" if sample_id.startswith("4_")
                                     else "0_safe_walkway_violation"))
    assert (cam["view_group"], cam["camera_id"], cam["area_id"], cam["device_id"]) == expected
    assert cam["source"] == "camera_map.json:view"


def test_view_without_camera_keeps_unknown_and_area():
    """V1 在主案例未使用，只分配 area、不编造 camera_id。"""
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
    assert cam["note"]  # 必须说明为什么没分到机位


def test_label_groups_is_stable_and_size_ordered():
    groups = [[5], [0, 1, 2], [3, 4]]
    ids = ["a", "b", "c", "d", "e", "f"]
    labeled = views.label_groups(groups, ids)
    assert list(labeled) == ["V1", "V2", "V3"]
    assert labeled["V1"] == ["a", "b", "c"]
    assert labeled["V2"] == ["d", "e"]
    assert labeled["V3"] == ["f"]

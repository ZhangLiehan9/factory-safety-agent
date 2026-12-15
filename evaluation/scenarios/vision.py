"""可选场景：用 YOLO11 在 V4 安全反例上检查误报（需要 ultralytics 与权重）。

环境变量：SAFETY_AGENT_YOLO_MODEL（兼容 D4_YOLO_MODEL）、SAFETY_AGENT_TEST_VIDEO_DIR。
"""
import json
import os
import sys
from pathlib import Path

import cv2
from ultralytics import YOLO

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
from safety_agent import config  # noqa: E402

output = ROOT / "evaluation" / "reports" / "evidence"
output.mkdir(parents=True, exist_ok=True)
model_path = config.env("SAFETY_AGENT_YOLO_MODEL", "D4_YOLO_MODEL")
if not model_path:
    raise SystemExit("未配置 YOLO 权重：设置 SAFETY_AGENT_YOLO_MODEL 后重跑")
model = YOLO(model_path)
video = Path(config.TEST_VIDEO_DIR) / "4_safe_walkway/4_te5.mp4"
capture = cv2.VideoCapture(str(video))
if not capture.isOpened():
    raise RuntimeError(f"Cannot decode {video}")
fps = capture.get(cv2.CAP_PROP_FPS)
frames = []
boundary = ((1400, 0), (1750, 1080))
max_outside_seconds = 0.0
outside_since = None
try:
    for tenth in range(38, 99, 2):
        capture.set(cv2.CAP_PROP_POS_FRAMES, round(tenth / 10 * fps))
        ok, image = capture.read()
        if not ok:
            raise RuntimeError(f"Cannot decode at {tenth / 10} s")
        index = int(capture.get(cv2.CAP_PROP_POS_FRAMES)) - 1
        result = model.predict(image, classes=[0], device="cpu", imgsz=640, conf=0.3, verbose=False)[0]
        people = [{"xyxy": box, "confidence": score} for box, score in
                  zip(result.boxes.xyxy.tolist(), result.boxes.conf.tolist())]
        seconds = index / fps
        # Restrict this fixture to the near portion of CAM-A01's right-hand walkway.
        # Bottom-center of a person box is only a ground-contact proxy.
        candidates = []
        for person in people:
            left, _, right, bottom = person["xyxy"]
            foot_x = (left + right) / 2
            if foot_x < 1450 or bottom < 700 or right >= image.shape[1] - 2 or bottom >= image.shape[0] - 8:
                continue
            line_x = boundary[0][0] + (boundary[1][0] - boundary[0][0]) * bottom / boundary[1][1]
            candidates.append(foot_x - line_x)
        outside = any(offset < -10 for offset in candidates)
        if outside:
            outside_since = seconds if outside_since is None else outside_since
            max_outside_seconds = max(max_outside_seconds, seconds - outside_since)
        else:
            outside_since = None
        frames.append({"seconds": seconds, "people": people, "boundary_offsets_px": candidates})
        if tenth in (38, 68, 98):
            cv2.imwrite(str(output / f"safe-yolo-{tenth}.jpg"), result.plot())
finally:
    capture.release()
assert any(frame["boundary_offsets_px"] for frame in frames), "No visible target at walkway boundary"
decision = "alert" if max_outside_seconds > 5 else "no_alert"
assert decision == "no_alert", "False alert on the safe counterexample"
(output / "safe-visual.json").write_text(json.dumps({
    "asset_id": "VID-SAFE-4_te5", "model": "yolo11n.pt", "frames": frames,
    "camera_boundary_pixels": boundary, "decision": decision,
    "max_observed_outside_seconds": max_outside_seconds
}, indent=2), encoding="utf-8")

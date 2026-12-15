"""Classical-CV perception helpers shared by the Day 4 on-site acceptance run.

Everything here is deliberately inspectable: no learned model is used, so each
conclusion in ``acceptance.py`` can be traced back to a threshold in this file.

Environment note: the host has no PaddleOCR/EasyOCR and no local VLM weights, but
``tesseract`` 4.1.1 (eng) is on PATH, so the device-number label is read with
Tesseract on top-hat / adaptive-threshold crops.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import cv2
import numpy as np

LABEL_PATTERN = re.compile(r"DEV-A0([12])")
TESSERACT = shutil.which("tesseract")

# A panel cover that is standing open exposes a dark interior cavity, which makes
# the share of very dark pixels jump. The threshold below was calibrated on the
# two labelled keyframes of this acceptance run (n=2) and must be revisited once
# more samples exist; ``acceptance.py`` reports it as an inferred, low-confidence
# verdict instead of a fact.
DARK_CAVITY_RATIO_THRESHOLD = 0.18
DARK_VALUE = 80


def tesseract_available() -> bool:
    return TESSERACT is not None


def _ocr_crop(image_gray: np.ndarray, scale: int = 4) -> str:
    """OCR one tight crop; returns the whitespace-stripped text."""
    if TESSERACT is None:
        return ""
    crop = cv2.resize(image_gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    _, crop = cv2.threshold(crop, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as handle:
        cv2.imwrite(handle.name, crop)
        path = handle.name
    try:
        result = subprocess.run(
            [TESSERACT, path, "stdout", "--psm", "7",
             "-c", "tessedit_char_whitelist=DEV-A012"],
            capture_output=True, text=True, timeout=60)
    finally:
        Path(path).unlink(missing_ok=True)
    return "".join(result.stdout.split())


def _candidate_rects(frame: np.ndarray) -> list[tuple[str, tuple[int, int, int, int]]]:
    """Locate bright label-shaped rectangles with four independent strategies."""
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    masks: list[tuple[str, np.ndarray]] = []

    for size in (31, 51):
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (size, size))
        top_hat = cv2.morphologyEx(gray, cv2.MORPH_TOPHAT, kernel)
        _, binary = cv2.threshold(top_hat, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        masks.append((f"tophat-{size}", cv2.morphologyEx(binary, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))))

    adaptive = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C,
                                     cv2.THRESH_BINARY, 81, -8)
    masks.append(("adaptive", cv2.morphologyEx(adaptive, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))))

    _, bright = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    masks.append(("bright", cv2.morphologyEx(bright, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))))

    found: list[tuple[str, tuple[int, int, int, int]]] = []
    for name, mask in masks:
        count, _, stats, _ = cv2.connectedComponentsWithStats(mask, 8)
        for index in range(1, count):
            x, y, width, height, area = (int(v) for v in stats[index])
            if width < 45 or height < 14:
                continue
            aspect = width / height
            if not 1.8 <= aspect <= 5.6:
                continue
            if area / (width * height) < 0.5:
                continue
            found.append((name, (x, y, width, height)))
    found.sort(key=lambda item: -item[1][2] * item[1][3])
    return found[:8]


def _overlap(a: tuple[int, int, int, int], b: tuple[int, int, int, int], iou: float = 0.5) -> bool:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    x0, y0 = max(ax, bx), max(ay, by)
    x1, y1 = min(ax + aw, bx + bw), min(ay + ah, by + bh)
    if x1 <= x0 or y1 <= y0:
        return False
    intersection = (x1 - x0) * (y1 - y0)
    union = aw * ah + bw * bh - intersection
    return intersection / union >= iou


def read_labels(frame: np.ndarray, pad: int = 8) -> list[dict]:
    """Return every ``DEV-A0[12]`` label that Tesseract confirms in this frame."""
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    height, width = gray.shape
    accepted: list[tuple[int, int, int, int]] = []
    reads: list[dict] = []
    for strategy, rect in _candidate_rects(frame):
        if any(_overlap(rect, other) for other in accepted):
            continue
        x, y, w, h = rect
        x0, y0 = max(0, x - pad), max(0, y - pad)
        x1, y1 = min(width, x + w + pad), min(height, y + h + pad)
        if x1 - x0 < 20 or y1 - y0 < 10:
            continue
        text = _ocr_crop(gray[y0:y1, x0:x1])
        match = LABEL_PATTERN.search(text)
        if not match:
            continue
        accepted.append(rect)
        reads.append({
            "strategy": strategy,
            "rect": [x, y, w, h],
            "raw_text": text,
            "device_id": f"DEV-A0{match.group(1)}",
            "area": w * h,
        })
    reads.sort(key=lambda item: -item["area"])
    return reads


def visual_descriptor(frame: np.ndarray) -> dict:
    """Cheap, explainable statistics used to infer the cover state."""
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    value = hsv[:, :, 2].astype(np.float32)
    saturation = hsv[:, :, 1].astype(np.float32)
    return {
        "mean_value": round(float(value.mean()), 2),
        "dark_ratio": round(float((value < DARK_VALUE).mean()), 4),
        "saturated_ratio": round(float(((saturation > 110) & (value > 60)).mean()), 4),
    }


def infer_cover_state(descriptor: dict) -> dict:
    """Infer 敞开/关闭 from the dark-cavity share; always flagged for human check."""
    ratio = descriptor["dark_ratio"]
    verdict = "open" if ratio >= DARK_CAVITY_RATIO_THRESHOLD else "closed"
    return {
        "verdict": verdict,
        "confidence": "low",
        "needs_human_check": True,
        "basis": (
            f"heuristic: dark_ratio={ratio:.4f} vs threshold {DARK_CAVITY_RATIO_THRESHOLD}; "
            "threshold calibrated on n=2 labelled keyframes only"
        ),
    }


def dominant_device(reads: list[dict]) -> tuple[str | None, dict]:
    """Majority vote over all label reads collected inside the observation window."""
    votes: dict[str, int] = {}
    for item in reads:
        votes[item["device_id"]] = votes.get(item["device_id"], 0) + 1
    if not votes:
        return None, {}
    ranked = sorted(votes.items(), key=lambda kv: (-kv[1], kv[0]))
    return ranked[0][0], dict(ranked)

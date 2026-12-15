"""画面可判读性检查：只输出「能不能判读」，不给安全结论。

阈值为亮度、对比度、遮挡比例与高频噪声四类纯 CV 统计量，与评测场景
``evaluation/scenarios/boundary.py`` 同源。
"""
from __future__ import annotations

import cv2
import numpy as np

LUMA_DARK = 45.0
LUMA_BLOWOUT = 205.0
BLUR_VAR_MIN = 10.0
OCCLUSION_EDGE_MIN = 1.5
OCCLUSION_RATIO_MAX = 0.30
NOISE_MEAN_MAX = 42.99


def judgeable(image):
    """返回 (ok, reason)。ok=False 时应要求补拍（missing += clear_frame）。"""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    luma = float(gray.mean())
    if cv2.Laplacian(image, cv2.CV_64F).var() < BLUR_VAR_MIN:
        return False, "画面过于模糊或不可用"
    if luma < LUMA_DARK:
        return False, "画面过暗（欠曝）"
    if luma > LUMA_BLOWOUT:
        return False, "画面过曝"
    small = cv2.resize(gray, (320, 180))
    lap = cv2.Laplacian(small, cv2.CV_32F, ksize=3)
    blurred = cv2.blur(np.abs(lap), (21, 21))
    if float((blurred < OCCLUSION_EDGE_MIN).mean()) > OCCLUSION_RATIO_MAX:
        return False, "画面被大面积遮挡"
    grad = cv2.Sobel(small, cv2.CV_32F, 1, 0, ksize=3) ** 2 + \
        cv2.Sobel(small, cv2.CV_32F, 0, 1, ksize=3) ** 2
    flat = grad < np.percentile(grad, 40)
    if flat.any() and float(np.abs(lap)[flat].mean()) > NOISE_MEAN_MAX:
        return False, "画面高频噪声过强"
    return True, None

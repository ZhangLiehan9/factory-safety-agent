#!/usr/bin/env python3
"""语音分支的缺失条件与噪声鲁棒性（可测部分）。

本机没有 funasr / SenseVoice，也没有麦克风，因此**语音识别准确率无法测量**。
可测且如实报告的是两件：

1. **缺音频分支**：现场研判服务在转写为空时必须给出「没有听清，请重复」并带上
   `missing=['speech']`，而不是继续给结论。这条用真实接口验证。
2. **能量门限鲁棒性**：把现场自采中文语音按不同信噪比混入工厂噪声，检查简单能量
   VAD 是否还能找到语音段。它只说明「前端有没有可能拿到语音」，**不代表识别准确率**。

用法:
    python evaluation/scenarios/noise_robustness.py
"""
import json
import os
import sys
import tempfile
import wave
from datetime import datetime

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "src"))
REPORTS = os.path.join(ROOT, "evaluation", "reports")

OUT_JSON = os.path.join(REPORTS, "noise_robustness.json")
SPEECH = os.path.join(ROOT, "evaluation", "assets", "speech.wav")
SNRS = (20, 10, 5, 0, -5)


def read_wav(path):
    with wave.open(path, "rb") as handle:
        params = handle.getparams()
        data = np.frombuffer(handle.readframes(handle.getnframes()), dtype=np.int16)
    if params.nchannels > 1:
        data = data.reshape(-1, params.nchannels).mean(axis=1)
    return data.astype(np.float32) / 32768.0, params.framerate


def add_noise(speech, snr_db, seed=20260608):
    rng = np.random.default_rng(seed)
    speech_power = float(np.mean(speech ** 2)) or 1e-12
    noise = rng.normal(0, 1, speech.shape).astype(np.float32)
    kernel = np.ones(8, dtype=np.float32) / 8.0
    noise = np.convolve(noise, kernel, mode="same").astype(np.float32)
    noise_power = float(np.mean(noise ** 2)) or 1e-12
    scale = np.sqrt(speech_power / (10 ** (snr_db / 10.0)) / noise_power)
    return speech + noise * scale


def energy_vad(signal, framerate, frame_ms=25):
    """能量门限 VAD：帧能量 > 中位数 + 6×MAD 视为语音帧。"""
    size = max(1, int(framerate * frame_ms / 1000))
    frames = [float(np.mean(signal[i:i + size] ** 2))
              for i in range(0, len(signal) - size, size)]
    if not frames:
        return {"frames": 0, "speech_ratio": 0.0, "detected": False}
    arr = np.array(frames)
    median = float(np.median(arr))
    mad = float(np.median(np.abs(arr - median))) or 1e-12
    threshold = max(median + 6 * mad, 1e-7)
    active = float((arr > threshold).mean())
    return {"frames": len(frames), "speech_ratio": round(active, 3),
            "detected": active > 0.1}


def check_missing_audio_branch():
    """用现场研判服务真实接口验证：转写为空时必须进入「speech」缺失分支。"""
    from fastapi.testclient import TestClient

    from safety_agent.service.context import Context
    from safety_agent.service.http_app import create_app

    with tempfile.TemporaryDirectory() as state_dir:
        app = create_app(Context(state_dir=state_dir), include_mcp=False)
        with TestClient(app, base_url="http://127.0.0.1:18080") as client:
            payload = {"event": "EVT-0_te21-001", "start": 1, "at": 2, "end": 3,
                       "mode": "voice", "source": "replay", "ms": 4000, "text": ""}
            response = client.post("/api/turn", json=payload)
            body = response.json() if response.status_code == 200 else {}
    return {
        "status_code": response.status_code,
        "missing": body.get("missing"),
        "reply": body.get("reply"),
        "has_speech_missing": "speech" in (body.get("missing") or []),
        "asks_to_repeat": "重复" in (body.get("reply") or ""),
    }


def main(argv=None):
    if not os.path.isfile(SPEECH):
        print("缺少自采语音: {}".format(SPEECH))
        return 2
    speech, framerate = read_wav(SPEECH)
    baseline = energy_vad(speech, framerate)

    rows = []
    for snr in SNRS:
        noisy = add_noise(speech, snr)
        vad = energy_vad(noisy, framerate)
        rows.append({"snr_db": snr, **vad})
        print("  SNR {:>4} dB -> speech_ratio {:.3f} detected={}".format(
            snr, vad["speech_ratio"], vad["detected"]))

    branch = check_missing_audio_branch()
    print("缺音频分支: status={} missing={} 要求复述={}".format(
        branch["status_code"], branch["missing"], branch["asks_to_repeat"]))

    payload = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "speech_sample": os.path.relpath(SPEECH, ROOT).replace("\\", "/"),
        "framerate": framerate,
        "duration_s": round(len(speech) / framerate, 3),
        "baseline_vad": baseline,
        "snr_sweep": rows,
        "missing_audio_branch": branch,
        "asr_accuracy": None,
        "asr_not_measured_reason": "本机未安装 funasr/SenseVoice，且无麦克风；"
                                   "该数字须在装有 ASR 的机器上用 "
                                   "evaluation/scenarios/onsite/acceptance.py 复测",
        "note": "能量 VAD 只说明前端能否拿到语音，不代表识别准确率",
    }
    os.makedirs(REPORTS, exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)

    ok = (branch["status_code"] == 200 and branch["has_speech_missing"]
          and branch["asks_to_repeat"])
    print("\n分支核对: {}".format("通过" if ok else "未通过"))
    print("已写入 {}".format(os.path.relpath(OUT_JSON, ROOT)))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

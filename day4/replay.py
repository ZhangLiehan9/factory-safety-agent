"""Day 4 server-side integration replay. Outputs evidence without modifying MCP services."""
import argparse
import json
import os
import re
import subprocess
import wave
from pathlib import Path
from urllib.request import Request, urlopen
import paths
from walkway import assess

OUT = Path(__file__).parent / "evidence"
LOG = {}


def mcp(port, tool, **arguments):
    request = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
               "params": {"name": tool, "arguments": arguments}}
    endpoint = os.environ.get("D4_MCP_URL")
    if not endpoint:
        host = os.environ.get("D4_MCP_HOST", "192.168.3.134")
        endpoint = f"http://{host}:{port}/mcp"
    with urlopen(Request(endpoint, json.dumps(request).encode(),
                         {"Content-Type": "application/json"}), timeout=15) as response:
        raw = json.load(response)
    LOG.setdefault("calls", []).append({"request": request, "response": raw})
    return json.loads(raw["result"]["content"][0]["text"])


def rules():
    boundary_cases = [
        ("2025-12-31", True, None, "alert"),
        ("2026-01-01", True, 5, "no_alert"),
        ("2026-01-01", True, 5.01, "alert"),
        ("2024-12-31", False, None, "review_required"),
    ]
    LOG["rule_boundary_checks"] = []
    for occurred_on, crossing, seconds, expected in boundary_cases:
        outcome = assess(occurred_on, crossing=crossing, seconds=seconds)
        assert outcome["decision"] == expected
        LOG["rule_boundary_checks"].append({"occurred_on": occurred_on, "seconds": seconds, **outcome})
    cases = {
        "EVT-0_te21-001": ("review_required", ["confirmed_crossing_duration"]),
        "EVT-4_te5-001": ("no_alert", []),
        "EVT-0_te23-001": ("review_required", ["authorization_work_order"]),
        "EVT-0_te29-001": ("review_required", ["judgeable_video"]),
        "EVT-NOT-FOUND-001": ("not_found", []),
    }
    for event_id, (decision, missing) in cases.items():
        result = mcp(18083, "get_event_evidence_d3", event_id=event_id)
        if event_id == "EVT-NOT-FOUND-001":
            assert result["status"] == "not_found" and not result["evidence"]
            continue
        assert result["status"] == "ok"
        evidence = result["evidence"][0]
        graph = result["facts"]["graph"]
        assert graph["status"] == "ok", graph
        record = graph["records"][0]
        # C's import fixture assigns this simulated business date to each of these samples.
        occurred_on = "2026-03-10"
        safe_label = "/4_safe_walkway/" in evidence["source_uri"]
        assessment = assess(occurred_on, crossing=False if safe_label else None,
                            gap=record["g.gap_type"])
        assert assessment["rule"]["version"] == record["SOP版本"]
        assert assessment["decision"] == decision
        if decision == "no_alert":
            assert "/4_safe_walkway/" in evidence["source_uri"]
        if missing == ["authorization_work_order"]:
            assert record["g.gap_type"] == "business" and not record["w.work_order_id"]
        if missing == ["judgeable_video"]:
            assert record["g.gap_type"] == "visual"
        LOG[event_id] = {"graph": record, "video": evidence, "occurred_on": occurred_on,
                         **assessment, "uses_dataset_label": safe_label}
    for event_id, expected in (("D2-OLD-001", "v1"), ("D2-NEW-001", "v2"),
                               ("D2-MISSING-001", "v2")):
        event = mcp(18082, "get_event_evidence", event_id=event_id)["facts"]
        scope = {key: event[key] for key in ("area_id", "occurred_at")}
        rule = mcp(18082, "lookup_applicable_rule", event_type=event["event_type"], **scope)
        assert rule["facts"]["rule_version"] == expected
        order = mcp(18082, "get_work_order", device_id=event["device_id"], **scope)
        assert order["status"] == "ok"
        if "permit" in rule["facts"]["required_evidence"]:
            permit = mcp(18082, "get_permit", work_order_id=order["facts"]["work_order_id"], **scope)
            assert permit["status"] == ("not_found" if event_id == "D2-MISSING-001" else "ok")
            LOG[event_id] = {"permit_status": permit["status"],
                             "missing": ["permit"] if permit["status"] == "not_found" else []}
        else:
            LOG[event_id] = {"permit_status": "not_required", "missing": []}


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", *map(str, args)], check=True)


def session_frame(video, timestamp):
    result = subprocess.run(
        ["ffmpeg", "-nostdin", "-y", "-i", str(video), "-vf",
         f"select=gte(t\\,{timestamp}),showinfo", "-frames:v", "1",
         str(OUT / "session-frame.jpg")], capture_output=True, text=True, check=True)
    match = re.search(r"pts_time:([\d.]+)", result.stderr)
    if match is None:
        raise RuntimeError("FFmpeg did not report the selected video frame timestamp")
    return float(match[1])


def audio_video(recording, session_id, event_id):
    talk = paths.TALK
    source = paths.SAFE_TEST
    video = source / "4_safe_walkway/4_te5.mp4"
    session = recording or OUT / "session.mp4"
    if recording is None:
        ffmpeg("-ss", "3.8", "-i", video, "-i", talk / "CosyVoice/asset/zero_shot_prompt.wav",
               "-map", "0:v:0", "-map", "1:a:0", "-t", "6", "-c:v", "libx264", "-c:a", "aac", session)
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type",
                            "-of", "csv=p=0", str(session)], capture_output=True, text=True, check=True)
    available = set(probe.stdout.splitlines())
    missing = [kind for kind in ("audio", "video") if kind not in available]
    if missing:
        prompts = {"audio": "请重新录制中文问句，并确认麦克风已采集到语音。",
                   "video": "请补拍被指向设备或通道，画面中需同时看清对象和附近标线。"}
        LOG["session"] = {"session_id": session_id, "event_id": event_id,
                          "status": "review_required", "missing": missing,
                          "follow_up": [prompts[kind] for kind in missing]}
        return
    from funasr import AutoModel
    from funasr.utils.postprocess_utils import rich_transcription_postprocess

    wav = OUT / "speech.wav"
    ffmpeg("-i", session, "-vn", "-ac", "1", "-ar", "16000", wav)
    with wave.open(str(wav)) as audio:
        end = audio.getnframes() / audio.getframerate()
    model = AutoModel(model=str(talk / "SenseVoice/model"), device="cpu", disable_update=True)
    text = rich_transcription_postprocess(model.generate(input=str(wav), language="auto", use_itn=True)[0]["text"])
    assert text.strip()
    frame_time = session_frame(session, end / 2)
    assert end / 2 <= frame_time < end
    ffmpeg("-ss", "6.8", "-i", video, "-frames:v", "1", OUT / "safe-counterexample.jpg")
    LOG["session"] = {"session_id": session_id, "event_id": event_id,
                      "simulated_pairing": recording is None, "transcript": text,
                      "audio_window_seconds": [0, end], "frame_requested_seconds": end / 2,
                      "frame_actual_seconds": frame_time, "frame": "session-frame.jpg"}
    missing_audio = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a",
                                    "-show_entries", "stream=index", "-of", "csv=p=0", str(video)],
                                   capture_output=True, text=True, check=True)
    LOG["original_video_audio"] = {"missing": ["audio"] if not missing_audio.stdout.strip() else []}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recording", type=Path)
    parser.add_argument("--session-id")
    parser.add_argument("--event-id")
    parser.add_argument("--output", type=Path, default=OUT)
    args = parser.parse_args()
    if args.recording and not (args.session_id and args.event_id):
        parser.error("--recording requires --session-id and --event-id")
    OUT = args.output
    OUT.mkdir(parents=True, exist_ok=True)
    try:
        rules()
        audio_video(args.recording, args.session_id or "D4-REPLAY-001",
                    args.event_id or "EVT-4_te5-001")
    finally:
        (OUT / "results.json").write_text(json.dumps(LOG, ensure_ascii=False, indent=2), encoding="utf-8")

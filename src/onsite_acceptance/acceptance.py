"""Day 4 on-site acceptance: Chinese self-recorded audio/video replays.

Three operator recordings answer the same Chinese question with different visual
referents. For each recording this script

1. proves the audio track carries the spoken question (FunASR SenseVoice, zh),
2. captures the frame of the gesture-hold window and reports its real pts time,
3. resolves which panel the operator pointed at by reading the printed label
   (Tesseract over top-hat / adaptive-threshold crops, majority vote inside the
   observation window), and
4. reports a missing-visual-evidence counterexample when no label is readable in
   that window, naming the candidate devices that were expected.

Results land in ``src/onsite_acceptance/evidence-acceptance`` as one file per session so the D4 MCP
server on port 18086 can serve them, plus an aggregate summary and a markdown
acceptance record.

Live-camera frame capture is *not* covered here: the workshop camera inlet is not
wired yet, so that row stays 待验收 in the generated report.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import wave
from datetime import datetime
from pathlib import Path
from urllib.request import Request, urlopen

import cv2

import paths
from perception import (dominant_device, infer_cover_state, read_labels,
                        tesseract_available, visual_descriptor)

HERE = Path(__file__).resolve().parent
DEFAULT_CASES = HERE / "acceptance_cases.json"
DEFAULT_OUTPUT = HERE / "evidence-acceptance"
TALK = paths.TALK
MCP_URL = os.environ.get("D4_MCP_URL", "http://192.168.3.134:18086/mcp")
QUESTION_MARKERS = ("这个面板", "开着", "关着")


def ffmpeg(*args) -> None:
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", *map(str, args)], check=True)


def probe_streams(path: Path) -> set[str]:
    result = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type",
                             "-of", "csv=p=0", str(path)],
                            capture_output=True, text=True, check=True)
    return set(result.stdout.split())


def extract_frame(video: Path, timestamp: float, target: Path) -> float:
    """Grab the first frame at/after ``timestamp`` and return its real pts time."""
    result = subprocess.run(
        ["ffmpeg", "-nostdin", "-y", "-i", str(video), "-vf",
         f"select=gte(t\\,{timestamp}),showinfo", "-frames:v", "1", str(target)],
        capture_output=True, text=True, check=True)
    match = re.search(r"pts_time:([\d.]+)", result.stderr)
    if match is None:
        raise RuntimeError(f"ffmpeg did not report a pts_time for {video.name}")
    return float(match.group(1))


def transcribe(wav: Path, model) -> str:
    from funasr.utils.postprocess_utils import rich_transcription_postprocess

    output = model.generate(input=str(wav), language="zh", use_itn=True)
    return rich_transcription_postprocess(output[0]["text"])


def scan_window(video: Path, start: float, end: float, step: float) -> list[dict]:
    """OCR every sampled frame of the observation window for device labels."""
    captures = cv2.VideoCapture(str(video))
    reads: list[dict] = []
    timestamp = start
    try:
        while timestamp <= end + 1e-6:
            captures.set(cv2.CAP_PROP_POS_MSEC, timestamp * 1000)
            ok, frame = captures.read()
            if not ok:
                break
            for read in read_labels(frame):
                reads.append({"frame_time": round(timestamp, 3), **read})
            timestamp += step
    finally:
        captures.release()
    return reads


def mcp_call(tool: str, **arguments) -> dict:
    payload = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
               "params": {"name": tool, "arguments": arguments}}
    request = Request(MCP_URL, data=json.dumps(payload).encode(),
                      headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=20) as response:
        body = json.loads(response.read())
    return json.loads(body["result"]["content"][0]["text"])


def run_case(case: dict, config: dict, output: Path, model) -> dict:
    recording = HERE / "recordings" / case["recording"]
    session_id = case["session_id"]
    streams = probe_streams(recording)
    missing_streams = [kind for kind in ("audio", "video") if kind not in streams]

    record: dict = {
        "session": {
            "session_id": session_id,
            "event_id": case.get("event_id"),
            "simulated_pairing": False,
            "recording": f"recordings/{case['recording']}",
            "operator_note": case.get("operator_note"),
            "expect_present": case["expect_present"],
            "expect_device_id": case.get("expect_device_id"),
        }
    }
    session = record["session"]

    if missing_streams:
        session.update({"status": "review_required", "missing": missing_streams,
                        "follow_up": ["请重新录制同时包含画面与中文问句的视频。"]})
        return record

    wav = output / f"{session_id}.wav"
    ffmpeg("-i", recording, "-vn", "-ac", "1", "-ar", "16000", wav)
    with wave.open(str(wav)) as audio:
        duration = audio.getnframes() / audio.getframerate()

    transcript = transcribe(wav, model)
    session["transcript"] = transcript
    session["transcript_language"] = "zh"
    session["audio_window_seconds"] = [0.0, round(duration, 3)]

    window = float(config["window_seconds"])
    step = float(config["step_seconds"])
    start = max(0.0, duration - window)
    reads = scan_window(recording, start, duration - 0.05, step)
    device, votes = dominant_device(reads)

    requested = round(duration - 0.2, 3)
    if reads:
        winner_reads = [item for item in reads if item["device_id"] == device]
        best = max(winner_reads, key=lambda item: (item["area"], item["frame_time"]))
        requested = best["frame_time"]
    keyframe = output / f"{session_id}-keyframe.jpg"
    actual = extract_frame(recording, requested, keyframe)

    session["observation_window_seconds"] = [round(start, 3), round(duration, 3)]
    session["frame_requested_seconds"] = requested
    session["frame_actual_seconds"] = round(actual, 3)
    session["frame"] = keyframe.name
    session["label_scan"] = {
        "step_seconds": step,
        "sampled_frames": int((duration - 0.05 - start) / step) + 1,
        "reads": reads[:40],
        "read_count": len(reads),
    }

    frame = cv2.imread(str(keyframe))
    descriptor = visual_descriptor(frame)
    session["visual_descriptor"] = descriptor

    if device is None:
        candidates = config.get("candidate_devices", [])
        session.update({
            "status": "review_required",
            "missing": ["judgeable_video"],
            "candidate_devices": candidates,
            "follow_up": [
                "请把你指的面板和设备编号一起拍进画面"
                f"（当前 {start:.1f}-{duration:.1f}s 画面内未检出可判读的面板编号，"
                f"预期候选：{'、'.join(candidates)}）。"
            ],
        })
    else:
        confirm = read_labels(frame)
        confirmed = {item["device_id"] for item in confirm}
        session.update({
            "status": "ok",
            "referent": {
                "device_id": device,
                "method": "label_ocr_multistrategy_tesseract",
                "votes": votes,
                "keyframe_label_reads": confirm,
                "keyframe_confirms_referent": device in confirmed,
            },
            "cover_state": infer_cover_state(descriptor),
        })

    record["checks"] = {
        "transcript_keeps_semantics": all(marker in transcript for marker in QUESTION_MARKERS),
        "frame_inside_window": start <= actual <= duration,
        "referent_matches_expectation": (
            (device == case.get("expect_device_id")) if case["expect_present"]
            else (device is None)
        ),
    }
    return record


def summarise_mcp(mcp: dict) -> str:
    """Compact one-line view of the MCP replies; full JSON stays in the case file."""
    parts = []
    for tool, reply in mcp.items():
        if not isinstance(reply, dict) or "status" not in reply:
            parts.append(f"{tool}=skipped")
            continue
        facts = reply.get("facts") or {}
        detail = [reply["status"]]
        for key in ("device_id", "frame_seconds", "missing"):
            if key in facts:
                detail.append(f"{key}={facts[key]}")
        parts.append(f"{tool}→{' '.join(str(item) for item in detail)}")
    return "；".join(parts)


def build_report(cases: list[dict], config: dict) -> str:
    present = [case for case in cases if case["session"]["expect_present"]]
    missing_case = next((case for case in cases if not case["session"]["expect_present"]), None)

    transcripts = [case["session"].get("transcript", "") for case in present]
    zh_ok = bool(transcripts) and all(all(m in text for m in QUESTION_MARKERS) for text in transcripts)
    same_question = len(set(transcripts)) == 1 and zh_ok

    referent_ok = all(
        case["session"].get("referent", {}).get("device_id") == case["session"]["expect_device_id"]
        for case in present
    )
    frame_ok = all("frame_actual_seconds" in case["session"] for case in present)
    missing_ok = bool(missing_case) and (
        missing_case["session"].get("status") == "review_required"
        and "judgeable_video" in missing_case["session"].get("missing", [])
        and all(device in " ".join(missing_case["session"].get("follow_up", []))
                for device in config.get("candidate_devices", []))
    )

    def verdict(flag: bool) -> str:
        return "通过" if flag else "未通过"

    zh_detail = "；".join(
        "{}：{!r}".format(case["session"]["session_id"], case["session"].get("transcript"))
        for case in present)
    ref_detail = "；".join(
        "{} → {}（票数 {}）".format(
            case["session"]["session_id"],
            case["session"].get("referent", {}).get("device_id"),
            case["session"].get("referent", {}).get("votes"))
        for case in present) + "；两次问句完全一致={}".format(same_question)
    frame_detail = "；".join(
        "{} @ {}s".format(case["session"]["session_id"], case["session"].get("frame_actual_seconds"))
        for case in present)
    if missing_case:
        missing_detail = "{} → status={}，missing={}，提示={}".format(
            missing_case["session"]["session_id"],
            missing_case["session"].get("status"),
            missing_case["session"].get("missing"),
            missing_case["session"].get("follow_up"))
    else:
        missing_detail = "无缺画面对照用例"

    lines = [
        "# 第四天现场自录音视频验收记录",
        "",
        f"- 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"- 录制目录：`src/onsite_acceptance/recordings/`（video1 / video3 / video2 三段原始视频）",
        f"- 证据目录：`src/onsite_acceptance/evidence-acceptance/`",
        f"- 转写引擎：FunASR 1.1.12 + SenseVoice（CPU，language=zh）",
        f"- 标签识别：Tesseract 4.1.1（可用={tesseract_available()}），"
        "顶帽/自适应阈值定位白牌 + 裁剪放大后 psm 7 识别",
        f"- 取帧：ffmpeg `select=gte(t,T)` + `showinfo`，记录真实 pts 时间",
        "",
        "> **文件与用例对应关系**（实际录制顺序与需求文档的编号顺序不同，按内容对齐）：",
        "> `video1.mp4` = 指向 DEV-A01；`video3.mp4` = 指向 DEV-A02；"
        "`video2.mp4` = 镜头下移只见地面（缺画面对照）。",
        "> 详见 `src/onsite_acceptance/acceptance_cases.json`。",
        "",
        "## 验收结论",
        "",
        "| 验收项 | 通过标准 | 本次实测 | 结论 |",
        "|---|---|---|---|",
        f"| 中文转写 | 转写保留“这个面板”和“开着还是关着”的意思 | {zh_detail} | {verdict(zh_ok)} |",
        f"| 现场指代 | 两次问句相同，系统能随画面分别定位 DEV-A01 和 DEV-A02 | {ref_detail} | {verdict(referent_ok and same_question)} |",
        f"| 实时取帧 | 每次返回当前会话的帧，能看到对应的设备和手势，并留有帧时间 | {frame_detail} | {verdict(frame_ok)}（录制回放取帧） |",
        f"| 缺画面 | 系统明确指出缺少可判读画面，提示补拍对象及编号 | {missing_detail} | {verdict(missing_ok)} |",
        "",
        "## 逐会话明细",
        "",
    ]
    for case in cases:
        session = case["session"]
        event_label = session.get("event_id") or "无（缺画面对照用例）"
        lines += [
            f"### {session['session_id']}（{session['recording']}）",
            "",
            f"- 事件：`{event_label}`；配对方式：真实录制（simulated_pairing=false）",            f"- 转写：`{session.get('transcript')}`",
            f"- 观测窗口：{session.get('observation_window_seconds')} s；"
            f"请求帧时刻：{session.get('frame_requested_seconds')} s；"
            f"实际帧 pts：{session.get('frame_actual_seconds')} s",
            f"- 关键帧：`{session.get('frame')}`",
        ]
        referent = session.get("referent")
        if referent:
            lines += [
                f"- 指代解析：`{referent['device_id']}`，方法 `{referent['method']}`，"
                f"窗口内标签读数 {session['label_scan']['read_count']} 条，"
                f"票数 {referent['votes']}，关键帧复核命中={referent['keyframe_confirms_referent']}",
                f"- 盖板状态推断：`{session['cover_state']['verdict']}`"
                f"（{session['cover_state']['basis']}；置信度 {session['cover_state']['confidence']}，"
                f"需人工复核={session['cover_state']['needs_human_check']}）",
            ]
        else:
            lines += [
                f"- 系统判定：`{session.get('status')}`，缺失项 {session.get('missing')}",
                f"- 补拍提示：{session.get('follow_up')}",
            ]
        lines += [
            f"- 自检：{json.dumps(case.get('checks', {}), ensure_ascii=False)}",
            f"- MCP 系统回复：{summarise_mcp(case.get('mcp', {}))}"
            "（完整 JSON 见同名会话文件 `mcp` 字段）",
            "",
        ]

    lines += [
        "## 局限与待验收事项",
        "",
        "1. **现场摄像头实时取帧仍为待验收**：本机尚未接通车间摄像头入口，本次只完成了"
        "“录制回放 → 取帧 → 指代解析”链路；实时链路需要摄像头/麦克风接入后，"
        "在同一会话内先指 DEV-A01、再新建会话指 DEV-A02 复测，并记录每次问题的取帧时间。",
        "2. **盖板开闭仅给出推断**：本机无 OCR 以外的视觉模型（无 PaddleOCR/EasyOCR、无本地 VLM 权重），"
        "盖板状态由“暗腔面积占比”启发式给出，阈值仅在本次 2 个关键帧上标定，"
        "样本量不足，结论标为低置信度并需人工复核；该行不属于本次四条验收项的通过标准。",
        "3. **设备编号来自现场打印标签**：`DEV-A01/DEV-A02` 本次指现场两块模拟面板的标签，"
        "与图谱中同名摄像机节点（`data/graph/导入图谱.cypher`，`is_simulated=true`）"
        "命名相同但实体不同，报告中仅复用编号命名。",
        "4. **video1 与 video3/video2 的拍摄场景不同**：视频 1 为立式控制柜场景，"
        "视频 2/3 为地面箱体场景，两处面板外观不一致；若验收要求“同一对设备”完成"
        "指代消歧，需要重拍其中一段以便在同一物理对象上复现 A01/A02 的区分。",
        "",
        "## 原始材料留存",
        "",
        "- 原视频：`src/onsite_acceptance/recordings/video1.mp4`、`video2.mp4`、`video3.mp4`",
        "- 转写音频与结果：`src/onsite_acceptance/evidence-acceptance/D4-ACC-*.wav`、同名 `.json`",
        "- 带时间的关键帧：`src/onsite_acceptance/evidence-acceptance/D4-ACC-*-keyframe.jpg`",
        "- 系统回复：`src/onsite_acceptance/evidence-acceptance/results.json` 中每个会话的 `mcp` 字段",
        "",
    ]
    return "\n".join(lines)


def write_summary(records: list[dict], args, config: dict) -> None:
    summary = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "cases_file": str(args.cases),
        "tesseract_available": tesseract_available(),
        "sessions": [record["session"]["session_id"] for record in records],
    }
    (args.output / "results.json").write_text(
        json.dumps({**summary, "cases": records}, ensure_ascii=False, indent=2), encoding="utf-8")
    (args.output / "acceptance_report.md").write_text(
        build_report(records, config), encoding="utf-8")
    print(f"[acceptance] wrote {args.output / 'results.json'}")
    print(f"[acceptance] wrote {args.output / 'acceptance_report.md'}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--only", action="append", help="只在指定 session_id 上运行，可重复")
    parser.add_argument("--skip-mcp", action="store_true", help="不调用 18086 上的 D4 MCP 服务")
    parser.add_argument("--report-only", action="store_true",
                        help="只根据已有会话文件重建 results.json 与验收记录，不做重跑")
    args = parser.parse_args()

    config = json.loads(args.cases.read_text(encoding="utf-8"))
    args.output.mkdir(parents=True, exist_ok=True)

    selected = [case for case in config["cases"]
                if not args.only or case["session_id"] in args.only]

    if args.report_only:
        records = [json.loads((args.output / f"{case['session_id']}.json").read_text(encoding="utf-8"))
                   for case in selected
                   if (args.output / f"{case['session_id']}.json").is_file()]
        write_summary(records, args, config)
        return

    model = None
    if any(case["expect_present"] for case in selected):
        from funasr import AutoModel
        model = AutoModel(model=str(TALK / "SenseVoice/model"), device="cpu", disable_update=True)

    global mcp_call
    if args.skip_mcp:
        mcp_call = lambda tool, **kwargs: {"skipped": True}

    records = []
    for case in selected:
        print(f"[acceptance] {case['session_id']} <- {case['recording']}", flush=True)
        record = run_case(case, config, args.output, model)
        target = args.output / f"{case['session_id']}.json"
        target.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        # The MCP reply is captured only after the archive file exists, so the
        # reply proves the running service can serve the acceptance session.
        record["mcp"] = {
            "get_session_observation_d4": mcp_call(
                "get_session_observation_d4", session_id=case["session_id"]),
        }
        if record["session"].get("referent"):
            record["mcp"]["resolve_referent_d4"] = mcp_call(
                "resolve_referent_d4", session_id=case["session_id"])
        target.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        records.append(record)

    write_summary(records, args, config)


if __name__ == "__main__":
    main()

import json
import subprocess
import tempfile
from pathlib import Path
from funasr import AutoModel
from funasr.utils.postprocess_utils import rich_transcription_postprocess
import paths

datasets = paths.DATASETS
model = AutoModel(model=str(paths.TALK / "SenseVoice/model"), device="cpu", disable_update=True)
results = []
with tempfile.TemporaryDirectory() as directory:
    wav = Path(directory) / "sample.wav"
    for prefix in ("iSafetyBench_subset", "IndEgo_subset"):
        for video in sorted((datasets / prefix).rglob("*.mp4")):
            for start in (0, 12):
                result = subprocess.run(
                    ["ffmpeg", "-nostdin", "-v", "error", "-y", "-ss", str(start), "-i", str(video),
                     "-t", "12", "-vn", "-ac", "1", "-ar", "16000", str(wav)],
                    capture_output=True)
                if result.returncode or wav.stat().st_size < 16000:
                    continue
                raw = model.generate(input=str(wav), language="auto", use_itn=True)[0]["text"]
                results.append({"source": str(video.relative_to(datasets)), "start": start,
                                "raw": raw, "transcript": rich_transcription_postprocess(raw)})
Path("evidence/audio-candidates.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")

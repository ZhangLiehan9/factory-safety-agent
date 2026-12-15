"""全局配置：路径、端口、环境变量。

所有路径都从本文件位置推导，因此在任意工作目录下运行结果一致。
环境变量统一以 ``SAFETY_AGENT_`` 为前缀；旧名称（如 ``DATASET_ROOT``、
``D6_SAFE_TEST``、``SAFE_VIDEO_ROOT``）保留为兼容别名。
"""
from __future__ import annotations

import os
from pathlib import Path

HERE = Path(__file__).resolve()
SRC_DIR = HERE.parents[1]
PROJECT_ROOT = HERE.parents[2]


def env(*names, default=None):
    """按顺序读取环境变量，返回第一个非空值。"""
    for name in names:
        value = os.environ.get(name)
        if value:
            return value
    return default


# ---------------- 数据（入库） ----------------
DATA_DIR = Path(env("SAFETY_AGENT_DATA_DIR", default=str(PROJECT_ROOT / "data")))
ANNOTATIONS_DIR = DATA_DIR / "annotations"
EVENTS_DIR = DATA_DIR / "events"
ARCHIVES_DIR = DATA_DIR / "archives"
GRAPH_DIR = DATA_DIR / "graph"
KNOWLEDGE_BASE_DIR = DATA_DIR / "knowledge_base"
SESSIONS_DIR = DATA_DIR / "sessions"

EVENTS_JSON = Path(env("SAFETY_AGENT_EVENTS_JSON", "EVENTS_JSON",
                       default=str(EVENTS_DIR / "events.json")))
SAMPLES_CSV = ANNOTATIONS_DIR / "samples.csv"
CAMERA_MAP_JSON = ANNOTATIONS_DIR / "camera_map.json"
EVALUATION_LOCK = ANNOTATIONS_DIR / "evaluation-lock.json"
ARCHIVE_JSON = ARCHIVES_DIR / "archive.json"
RELEASES_SEED = ARCHIVES_DIR / "releases.json"

# ---------------- 运行产物（不入库） ----------------
VAR_DIR = Path(env("SAFETY_AGENT_VAR_DIR", default=str(PROJECT_ROOT / "var")))
ARTIFACTS_DIR = VAR_DIR / "artifacts"
INVENTORY_JSON = ARTIFACTS_DIR / "video_inventory.json"
INVENTORY_CSV = ARTIFACTS_DIR / "video_inventory.csv"
VIEWS_JSON = ARTIFACTS_DIR / "views.json"
CLIP_MAP_CSV = ARTIFACTS_DIR / "mappings" / "clip_map.csv"
FRAME_DIR = VAR_DIR / "frames"
CLIP_DIR = VAR_DIR / "clips"
DEGRADED_DIR = VAR_DIR / "degraded"
REVIEW_DIR = VAR_DIR / "review"
RUNS_DIR = VAR_DIR / "runs"
STATE_DIR = VAR_DIR / "state"

# ---------------- 数据集 ----------------
DEFAULT_DATASET_ROOT = (
    PROJECT_ROOT / "datasets"
    / "Video Dataset for Safe and Unsafe Behaviours"
    / "Safe and Unsafe Behaviours Dataset"
)
DATASET_ROOT = Path(env("SAFETY_AGENT_DATASET_ROOT", "DATASET_ROOT",
                        default=str(DEFAULT_DATASET_ROOT)))
TEST_VIDEO_DIR = Path(env("SAFETY_AGENT_TEST_VIDEO_DIR", "SAFE_VIDEO_TEST_DIR",
                          "D6_SAFE_TEST", "SAFE_VIDEO_ROOT", "SAFE_TEST_ROOT",
                          default=str(DATASET_ROOT / "test")))

# ---------------- 服务 ----------------
SERVICE_NAME = "workshop-safety-agent"
SERVICE_HOST = env("SAFETY_AGENT_HOST", default="127.0.0.1")
SERVICE_PORT = int(env("SAFETY_AGENT_PORT", default="18080"))
PUBLIC_BASE_URL = env("SAFETY_AGENT_BASE_URL",
                      default="http://{}:{}".format(SERVICE_HOST, SERVICE_PORT)).rstrip("/")

SPLITS = ("test", "train")
URI_SCHEME = "saferaw"
SCHEMA_VERSION = "1.1"

# 抽帧允许的最大偏差（秒）。超过则标记为 clamped。
FRAME_TOLERANCE = 0.1

# 事件涉及的模拟事发日（档案里的工单/规则按此日查询）。
SIMULATION_DATE = "2026-03-10"


def ensure_runtime_dirs():
    for path in (ARTIFACTS_DIR, CLIP_MAP_CSV.parent, FRAME_DIR, CLIP_DIR,
                 DEGRADED_DIR, REVIEW_DIR, RUNS_DIR, STATE_DIR):
        path.mkdir(parents=True, exist_ok=True)


def rel_to_root(abs_path):
    """绝对路径 -> 相对仓库根的正斜杠路径，便于跨机器复跑。"""
    rel = os.path.relpath(os.path.abspath(str(abs_path)), str(PROJECT_ROOT))
    return rel.replace(os.sep, "/")


def playback_url(event_or_uri, start=None, end=None):
    """生成原片播放页链接（/play）。"""
    uri = event_or_uri
    if isinstance(event_or_uri, dict):
        uri = event_or_uri.get("video_uri")
        start = event_or_uri.get("start_time")
        end = event_or_uri.get("end_time")
    if not uri:
        return None
    from urllib.parse import quote
    url = "{}/play?uri={}".format(PUBLIC_BASE_URL, quote(uri, safe=""))
    if start is not None:
        url += "&start={}".format(round(float(start), 3))
    if end is not None:
        url += "&end={}".format(round(float(end), 3))
    return url

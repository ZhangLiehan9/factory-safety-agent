"""onsite 场景（现场自录验收）的路径常量。

需要服务器上的自录视频、SenseVoice 模型与 Tesseract；默认沿用原部署路径，
可用环境变量覆盖：

    D4_ROOT           部署根目录
    D4_TALK           qwenVL_video_talk（SenseVoice 模型）
    D4_DATASETS       数据集根
    D4_SAFE_TEST      原片 test 目录
    SAFETY_AGENT_ONSITE_RECORDINGS  三段现场录制所在目录
    SAFETY_AGENT_BASE_URL / D4_MCP_URL  MCP 地址（默认本机统一服务）
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "src"))

from safety_agent import config  # noqa: E402

DEPLOY_ROOT = Path(config.env("D4_ROOT", default="/data2/xsq"))
TALK = Path(config.env("D4_TALK", default=str(DEPLOY_ROOT / "qwenVL_video_talk")))
DATASETS = Path(config.env("D4_DATASETS", default=str(DEPLOY_ROOT / "ICT_datasets")))
SAFE_TEST = Path(config.env("D4_SAFE_TEST", default=str(config.TEST_VIDEO_DIR)))
RECORDINGS = Path(config.env(
    "SAFETY_AGENT_ONSITE_RECORDINGS",
    default=str(ROOT / "evaluation" / "assets" / "recordings")))
OUTPUT = Path(config.env(
    "SAFETY_AGENT_ONSITE_OUTPUT",
    default=str(ROOT / "evaluation" / "reports" / "onsite")))
YOLO_MODEL = Path(config.env("SAFETY_AGENT_YOLO_MODEL", "D4_YOLO_MODEL",
                             default=str(DEPLOY_ROOT
                                         / "ObjectDection/YOLO-ultralytics/YOLO11/yolo11n.pt")))
MCP_URL = config.env("D4_MCP_URL", default=config.PUBLIC_BASE_URL + "/mcp")

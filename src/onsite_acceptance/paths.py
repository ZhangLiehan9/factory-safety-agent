"""第 4 天脚本的路径解析。

这些脚本原先写死服务器的 /data2/xsq 布局，迁移到其他机器时用环境变量覆盖即可，
不设置时保持原值，行为与服务器上一致。

    D4_ROOT       默认 /data2/xsq
    D4_TALK       qwenVL_video_talk（SenseVoice 模型、CosyVoice 参考音）
    D4_DATASETS   数据集根
    D4_SAFE_TEST  SafeUnsafe 的 test 目录（原片所在）
    D4_YOLO_MODEL YOLO11 权重
    D4_MCP_URL    验收用的 MCP 地址（acceptance.py）
    D4_MCP_HOST   MCP 主机名，配合端口拼地址（replay.py）
"""
import os
from pathlib import Path

ROOT = Path(os.environ.get("D4_ROOT", "/data2/xsq"))
TALK = Path(os.environ.get("D4_TALK", str(ROOT / "qwenVL_video_talk")))
DATASETS = Path(os.environ.get("D4_DATASETS", str(ROOT / "ICT_datasets")))
SAFE_TEST = Path(os.environ.get("D4_SAFE_TEST",
                                str(DATASETS / "SafeUnsafe_subset" / "test")))
YOLO_MODEL = Path(os.environ.get("D4_YOLO_MODEL",
                                 str(ROOT / "ObjectDection/YOLO-ultralytics/YOLO11/yolo11n.pt")))

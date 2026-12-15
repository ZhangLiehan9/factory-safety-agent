# 第二周联调

从本目录运行。使用 Python 3.11+，安装 fastapi、uvicorn、opencv-python、numpy、httpx 和 mcp<2。依赖同级的 `src/onsite_acceptance`、`src/onsite_review` 目录。

- python server.py 启动本机演示 http://127.0.0.1:18089/ 。SAFE_VIDEO_ROOT 指向 Safe and Unsafe Behaviours 的 test 目录。第六天现场取帧还依赖 src/onsite_review/README.md 中说明的原片位置。
- python readonly_mcp.py 启动只读服务，默认 http://127.0.0.1:18091/mcp 。在受信内网部署时设置 MCP_BIND 为服务器内网地址，限制访问来源。该服务没有独立身份验证。
- Nexent“我的 MCP”添加 workshop-history-w2 并启用。智能体绑定 trace_history、check_rule；将 agent-prompt.md 置于原巡检提示词之前。车间安全知识库保留旧版本并上传 fixtures/SOP_v3.0.md。
- release-v3.json 记录项目用户批准的模拟发布。已有 local/audit.json 时优先使用本机审核记录。第4条自 2026-04-01 起适用于 AREA-A 检修。模拟案例不可作为真实企业授权。
- python verify_week.py 在隔离目录回归，生成 regression.json。evaluation-lock.json 固定评测样本。freeze.py 生成干扰样例还需本机 src/onsite_acceptance/evidence/speech.wav。视频和音频不随库分发。平台已添加并绑定两项工具，知识库显示 v3 已就绪。服务端历史查询与版本选择通过测试。Nexent 调试曾输出错误记录，最终回答准确性待验收。智能体保持草稿。

## 评测清单以 src/eval/manifest.csv 为准

`evaluation-lock.json` 现在只作为变更记录保留。统一清单在 [src/eval/manifest.csv](../eval/manifest.csv)：
本目录锁定的 12 条记为 `purpose=perception`，主案例 6 条记为 `purpose=main_case`，
两者分别统计、不合并分母。`python src/eval/build_manifest.py` 每次都会核对本文件的 sha256，
不一致会直接报错。

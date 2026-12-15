# 第 6 天现场研判

在本目录运行 `python serve.py`，打开 http://127.0.0.1:18088/ 。依赖同级的
`src/onsite_acceptance`（通道规则引擎）、`datasets/`（原片）。若迁移环境，安装
fastapi、uvicorn、opencv-python、httpx、mcp<2（本机 MCP 已装入 `.deps/`）。

默认取原片约 4 秒的固定演示帧。原片位置默认
`datasets/Video Dataset for Safe and Unsafe Behaviours/Safe and Unsafe Behaviours Dataset/test`，
可用 `D6_SAFE_TEST` 覆盖。开启摄像头后使用现场画面。点中文语音提问，说“为什么报警”，
第二轮说“工单编号是 WO-20260310-01”。浏览器不支持识别时可输入文字。关闭摄像头或刷新结束。
页面显示会话 ID。语音服务可能联网，须使用获准素材。

Nexent 在能访问本机的环境注册 Streamable HTTP 地址 http://127.0.0.1:18088/mcp，绑定
`get_session_observation_d6` 和同目录 Skill。远端平台不能直接使用本机回环地址。服务仅供本机测试，
会话重启失效。`runs/` 保存转写、帧、工具调用和时延时间戳，不存原始录音。首音以浏览器播放启动
事件估计。

`judgeable()` 用纯 CV 统计量判断画面能否判读：模糊、欠曝、过曝、大面积遮挡、高频噪声都会
返回 `clear_frame` 并提示补拍，不给安全结论。阈值与 `src/eval/boundary_cases.py` 同源。

## 复跑

- `python -X utf8 verify.py`：进程内接口测试，结果见 `验收.json`。覆盖两轮追问、缺音频、
  错工单号、指代不明、事件/时间越界（409/422）与 MCP `get_session_observation_d6`。
- `python record_browser_evidence.py`：把 `runs/audit.jsonl` 整理成「真实浏览器双轮会话」
  验收记录 `evidence-browser.json`。

### 已补齐的缺口（2026-12-14）

| 项 | 结果 | 证据 |
|---|---|---|
| 真实浏览器双轮会话 | 同一事件第 1 轮「为什么报警？」、第 2 轮「工单编号是 WO-20260310-01」 | `evidence-browser.json` |
| 画面不可判读 | `judgeable()` 对遮挡/欠曝/过曝/噪声判不可判读并要 `clear_frame` 补拍 | `src/eval/boundary_cases.json` |
| 缺音频分支 | 空转写时 `missing=['speech']` 并要求复述 | `src/eval/noise_robustness.json` |
| 接口回归 | `verify.py` PASS（含 `/turn` 的 409/422 分支） | `验收.json` |

### 仍未验证

- **真机麦克风与噪声下的 ASR 准确率**：本机无输入设备、无 funasr/SenseVoice。
  `src/eval/noise_robustness.py` 只测能量 VAD 的 SNR 扫描（20/10/5/0/-5 dB）。
- **Nexent 平台侧绑定**：需平台账号，四期配置与 Skill 见 `deliverables/prelim/`。
  MCP 协议层由 `src/eval/protocol_acceptance.py` 覆盖（initialize → tools/list → tools/call）。

## 仓库复跑说明

服务读取随仓库提交的 `cards.json`，取自第 5 天权威取证事件卡中的两个模拟案例，无需外部验收记录。
原始视频未随代码分发。运行验收脚本前，将获准使用的 `0_te21.mp4` 放在
`datasets/Video Dataset for Safe and Unsafe Behaviours/Safe and Unsafe Behaviours Dataset/test/0_safe_walkway_violation/`
下，或用 `D6_SAFE_TEST` 指向实际位置。缺少视频时服务仍可启动，回放会提示补拍。
`验收.json` 为开发机实测记录，帧文件仅保存在本机 `runs/`（已 gitignore）。

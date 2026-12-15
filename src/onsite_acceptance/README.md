# 第 4 天：现场自录音视频验收

从服务器（2026-12-12 运行）合入的第 4 天验收脚本与证据：用**真实自录的中文语音与现场画面**
验证「同一句问句、不同画面 → 指代到不同设备」，以及「画面里没有可判读对象时明确要缺证」。

结论见 [evidence-acceptance/acceptance_report.md](evidence-acceptance/acceptance_report.md)：
转写、现场指代、实时取帧、缺画面四项均通过。

## 三个会话

同一句问句「这个面板的盖板是开着还是关着？」，只换画面：

| 会话 | 录制 | 期望 | 实测 |
|---|---|---|---|
| `D4-ACC-A01` | `recordings/video1.mp4` | `DEV-A01` | 指代 `DEV-A01`（标签读数 7 条，票数 7），帧 13.125 s，盖板 `closed`（低置信，需人工复核） |
| `D4-ACC-A02` | `recordings/video3.mp4` | `DEV-A02` | 指代 `DEV-A02`（12 条，票数 12），帧 14.625 s，盖板 `open`（低置信） |
| `D4-ACC-MISSING` | `recordings/video2.mp4` | 无对象 | `status=review_required`，`missing=['judgeable_video']`，提示补拍设备编号 |

链路：FunASR 1.1.12 + SenseVoice（CPU，中文）转写 → Tesseract 4.1.1 读设备白牌 →
ffmpeg `select=gte(t,T)` 取帧并记录真实 pts → MCP `get_session_observation_d4` /
`resolve_referent_d4` 返回设备与帧时间。

## 异常分支（缺音频 / 缺画面）

除上面三个会话，另有两组退化会话，均返回 `review_required` 并**只提示缺什么**，不给结论：

| 会话 | 缺项 | 系统提示 | 记录 |
|---|---|---|---|
| `D4-MISSING-AUDIO` | `audio` | 请重新录制中文问句，并确认麦克风已采集到语音 | `evidence-noaudio/results.json` |
| `D4-MISSING-VIDEO` | `video` | 请补拍被指向设备或通道，画面中需同时看清对象和附近标线 | `evidence-novideo/results.json` |

两组证据里同时保留了当时的图谱返回与 MCP 调用记录，可用于核对「缺证时业务记录有没有被误用」。

## 文件

| 文件 | 作用 |
|---|---|
| `acceptance.py` | 三会话验收主流程，输出 `evidence-acceptance/` |
| `perception.py` | 设备编号定位与盖板状态启发式（纯 OpenCV 经典方法） |
| `scan_audio.py` | 对 iSafetyBench / IndEgo 音轨做候选转写扫描 |
| `replay.py` | 服务端集成回放，产出证据但不修改 MCP 服务 |
| `verify_safe_visual.py` | YOLO11 在 V4 安全反例上的误报检查（结论 `no_alert`） |
| `service.py` | 把已核验的会话观察与 C 侧模拟通道规则暴露为 MCP |
| `transport.py` | 会话通道传输层 |
| `walkway.py` | 按事件日期判定 C 侧模拟通道规则所需证据 |
| `paths.py` | 路径解析，见下 |
| `acceptance_cases.json` | 三个会话的录制、期望设备与操作说明 |
| `evidence/` | 安全反例 YOLO 证据、会话帧、音频候选、`speech.wav`（`src/history_trace/freeze.py` 生成干扰样例要用） |
| `evidence-acceptance/` | 三会话的转写、帧、MCP 返回、验收报告 |
| `evidence-indego/` | IndEgo 检修音频链路验证结果 |
| `evidence-noaudio/` | **缺音频分支**：`D4-MISSING-AUDIO` → `review_required` + `missing=['audio']`，提示「请重新录制中文问句」 |
| `evidence-novideo/` | **缺画面分支**：`D4-MISSING-VIDEO` → `review_required` + `missing=['video']`，提示「请补拍被指向设备或通道」 |

day4 自带的 `player/`（原片播放页 + 服务）与 [src/neo4j_validation/sample_player.html](../neo4j_validation/sample_player.html)
是同一份，仓库只保留后者（含加载失败提示），未重复提交。

## 路径配置

脚本原写死服务器 `/data2/xsq` 布局，现统一走 `paths.py`，环境变量覆盖即可：

| 变量 | 含义 | 默认 |
|---|---|---|
| `D4_ROOT` | 服务器根 | `/data2/xsq` |
| `D4_TALK` | `qwenVL_video_talk`（SenseVoice 模型、CosyVoice 参考音） | `$D4_ROOT/qwenVL_video_talk` |
| `D4_DATASETS` | 数据集根 | `$D4_ROOT/ICT_datasets` |
| `D4_SAFE_TEST` | SafeUnsafe `test` 目录 | `$D4_DATASETS/SafeUnsafe_subset/test` |
| `D4_YOLO_MODEL` | YOLO11 权重 | `$D4_ROOT/ObjectDection/YOLO-ultralytics/YOLO11/yolo11n.pt` |
| `D4_MCP_URL` | 验收用的 MCP 地址 | `http://192.168.3.134:18086/mcp` |
| `D4_MCP_HOST` | 回放用 MCP 主机（配端口拼地址） | `192.168.3.134` |

本机复跑示例：

```powershell
$env:D4_SAFE_TEST = 'D:\factory-safety-agent\datasets\Video Dataset for Safe and Unsafe Behaviours\Safe and Unsafe Behaviours Dataset\test'
$env:D4_TALK      = 'D:\models\qwenVL_video_talk'
$env:D4_YOLO_MODEL = 'D:\models\yolo11n.pt'
python src\onsite_acceptance\verify_safe_visual.py      # 只依赖 cv2 + ultralytics
python src\onsite_acceptance\acceptance.py --help       # 需要 funasr（见 retest.log 环境）
```

## 未合入的素材

以下原始录制体积较大且属于受控自采素材，**没有**进入仓库，需要时从服务器
`/data2/xsq/.../day4/` 复制到同名位置：

- `recordings/video1.mp4`、`video2.mp4`、`video3.mp4`（三段现场录制，约 7.6 MB）
- `evidence/session.mp4`（4.9 MB）、`indego-12s.mp4`（1.1 MB）

`evidence-acceptance/` 里的三份 `.wav`（各约 480 KB）是验收实际使用的音频，
`evidence/speech.wav`（112 KB）是 `src/history_trace/freeze.py` 的干扰样例来源，均已随仓库保留，
可直接用 SenseVoice 复跑转写。

> 服务器上另有 `evidence-acceptance/before-retest.92CViN/`（复测前的备份，约 1.5 MB）
> 和 `.ultralytics/` 缓存，未入库；复测差异见 `evidence-acceptance/retest.log`。

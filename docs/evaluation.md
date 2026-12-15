# 评测

评测脚本与报告都在 `evaluation/`：`build_manifest.py` 生成清单，`metrics.py` 汇总指标，
`scenarios/` 下是 9 个验证场景，产物统一写到 `evaluation/reports/`。

原则：**只报告真正测得到的量**，不填好看的数。检测模型尚未接入，事件区间来自人工标注，
因此召回率与误报率明确记为 `null` + `detector_not_connected`，而不是用目录标签自证。

## 评测清单 `evaluation/manifest.csv`

18 条，用 `purpose` 区分两类，**分别报告、不合并分母**：

| purpose | 条数 | 来源 | 用途 | 是否已有事件 |
|---|---:|---|---|---|
| `main_case` | 6 | `data/annotations/samples.csv` | 事件产出、定位精度、回放 | 有（6/6） |
| `perception` | 12 | `data/annotations/evaluation-lock.json` | 召回/误报（感知评测） | 尚无（0/12） |

```powershell
python evaluation/build_manifest.py          # 生成并核对 sha256
python evaluation/build_manifest.py --check  # 只校验数据集与清单是否一致
```

## 场景与报告

| 脚本 | 测什么 | 报告 |
|---|---|---|
| `evaluation/scenarios/locate.py` | 解码、事件产出、区间合法、关键帧、片段映射、复核签字、机位编码 | `locate.json` |
| `evaluation/scenarios/boundary.py` | 57 段真实通道片段的亮度/遮挡/噪声筛查；从 0_te21 派生遮挡/欠曝/过曝/噪声四组变体，验证均被判不可判读 | `boundary_cases.csv/json`、`evidence/boundary-degraded.jpg` |
| `evaluation/scenarios/rule_versions.py` | 同一原片 3.0s/7.5s 两段区间对照 v1.0/v2.0/v3.0；v3 另要求作业许可 | `rule_version_cases.csv/json` |
| `evaluation/scenarios/failure_branches.py` | 启动统一服务 + 4 个故障桩，注入 8 类失败（参数缺失/未知工具/not_found/超时/500/非 JSON/断连） | `failure_branches.json` |
| `evaluation/scenarios/noise_robustness.py` | 能量 VAD 的 SNR 扫描（20/10/5/0/-5 dB）与空转写「缺音频」分支 | `noise_robustness.json` |
| `evaluation/scenarios/mcp_protocol.py` | initialize → tools/list → tools/call：工具契约、必填参数、版本边界、工单/许可/历史 | `mcp_protocol.json` |
| `evaluation/scenarios/interaction.py` | 两轮追问与缺证分支的完整响应耗时（文本模式） | `interaction.json` |
| `evaluation/scenarios/browser_session.py` | 把浏览器会话日志（`var/runs/audit.jsonl`）整理成双轮证据 | `browser_session.json` |
| `evaluation/scenarios/onsite/acceptance.py` | 可选：现场自录音频的中文转写、指代解析、缺画面（需 funasr/SenseVoice、Tesseract、ffmpeg） | `onsite/` |
| `evaluation/scenarios/vision.py` | 可选：YOLO11 在 V4 安全反例上的误报检查（需 ultralytics 与权重） | `evidence/safe-visual.json` |

`evaluation/metrics.py` 汇总指标并写 `reports/metrics.json` 与 `reports/METRICS.md`。

## 当前结果（2026-12-15，Windows 11 / 16 线程 / 纯 CPU / 无 ffmpeg）

| 指标 | 值 |
|---|---|
| 解码成功率 | 691/691（100%） |
| 事件 URI 可解析 | 6/6 |
| 主案例事件覆盖 | 6/6 |
| 感知评测集事件覆盖 | 0/12（尚无事件，如实反映） |
| 关键帧时间误差 | p50 **11.95 ms** / max 21.7 ms（18 帧全部 ok） |
| 片段时长误差 | p50 **0.012 s** / max 0.022 s（6 段，偏移不一致 0 条） |
| 回放导出时延 | p50 **2487.2 ms** / max 3066.3 ms（n=6，含片段导出 + 关键帧） |
| 交互完整响应（文本） | 首轮 194.58 ms，第二轮 179.69 ms，缺证分支 0.05 ms |
| 资源 | 峰值 RSS 218.1 MB，未使用 GPU |
| 召回率 / 误报率 | `null` — `detector_not_connected` |
| 首音时延 | 未测（需真机麦克风） |

场景结果：`locate.json` 通过；`boundary_cases.json` 真实 57 段 0 条命中阈值、四组受控
变体全部判不可判读；`rule_version_cases.json` 6 项核对通过；`failure_branches.json`
8 类失败全部归类正确；`noise_robustness.json` SNR ≥ 0 dB 可检出、-5 dB 不可检出，缺音频
分支返回 `speech`；`mcp_protocol.json` 12 项检查通过；`interaction.json` 三轮时延如上。

## 复跑

```powershell
python -m safety_agent build                    # 先构建 var 产物
python evaluation/build_manifest.py --check
python evaluation/scenarios/locate.py --require-review
python evaluation/scenarios/rule_versions.py
python evaluation/scenarios/boundary.py --degraded-only   # 复用已筛查结果，只重做退化变体
python evaluation/scenarios/noise_robustness.py
python evaluation/scenarios/mcp_protocol.py
python evaluation/scenarios/failure_branches.py
python evaluation/scenarios/interaction.py
python evaluation/metrics.py
```

可选场景（本机未装依赖时会明确失败/跳过，不伪造结果）：

- 现场自录验收：`cd evaluation/scenarios/onsite && python acceptance.py`（需
  `D4_TALK` 指向 SenseVoice 模型、`SAFETY_AGENT_ONSITE_RECORDINGS` 指向三段录制）。
- YOLO 误报检查：设置 `SAFETY_AGENT_YOLO_MODEL` 后 `python evaluation/scenarios/vision.py`。
- 真实浏览器双轮：浏览器打开服务页面操作后，`python evaluation/scenarios/browser_session.py`。

## 已知局限

- **召回率/误报率**：`event_type` 直接取自目录标签，区间来自人工标注；接检测模型后按同一份
  manifest 重算即可。
- **首音时延与噪声下 ASR 准确率**：本机无麦克风、无 funasr/SenseVoice；能量 VAD 结果不代表
  识别准确率。
- **真实异常画面**：57 段真实片段中未发现自然遮挡/异常光照/强噪声，缺证分支目前靠受控
  合成变体验证。
- **Nexent 平台侧绑定与对话**：需平台账号；协议层由 `mcp_protocol.py` 覆盖。

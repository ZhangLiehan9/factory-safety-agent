# 音视频侧评测

统一清单与指标口径。**所有数字都可由本目录脚本复跑得到**，不手填。

## 目录

| 文件 | 作用 |
|---|---|
| `manifest.csv` | 唯一评测清单（18 条，按 `purpose` 分两类），由脚本生成，不手改 |
| `build_manifest.py` | 合并 `src/video_pipeline/samples.csv` 与 `src/history_trace/evaluation-lock.json`，逐条核对 sha256 |
| `metrics.py` | 按清单计算指标，输出 `metrics.json` 与 `METRICS.md` |
| `metrics.json` / `METRICS.md` | 最近一次运行的原始数据与可读报表 |
| `boundary_cases.py` | 第 8 天：筛查 57 段通道片段（亮度/对比度/遮挡/噪声），并派生 4 组受控退化变体 |
| `rule_version_cases.py` | 第 9 天：同一原片不同时长区间对照 SOP v1/v2/v3 的判定差异 |
| `failure_branches.py` | 第 10 天：注入超时、500、断连、参数错误等 7 类失败，核对下游不编造结论 |
| `noise_robustness.py` | 第 6 天：不同信噪比下的能量 VAD 与「缺音频」分支 |
| `protocol_acceptance.py` | 第 6 天：按 Nexent 客户端顺序走一遍 MCP 协议（initialize→tools/list→tools/call） |

## 两套清单为什么合成一份

原先存在两套互不相干的清单，D12 统计召回率时会给两个不同分母：

| 来源 | 条数 | 内容 | 问题 |
|---|---|---|---|
| `src/video_pipeline/samples.csv` | 6 | 主案例：有区间、有角色、有人工复核签字 | 与 A 侧锁定清单不重叠 |
| `src/history_trace/evaluation-lock.json` | 12 | `0_te10–15` + `4_te10–15`，只有 sha256 | 没有区间与事件，无法单独算指标 |

现在合并为 `manifest.csv`，用 `purpose` 列区分：

| purpose | 条数 | 用途 | 是否已有事件 |
|---|---|---|---|
| `main_case` | 6 | 事件产出、定位精度、回放 | 有（6/6） |
| `perception` | 12 | 召回 / 误报（感知算法评测） | **尚无**（0/12） |

**指标必须按 purpose 分别报告，不得合并成一个分母。** 这一点写进 README 与
METRICS.md，避免答辩时被问到「18 条为什么只有 6 个事件」。

## 口径

| 指标 | 定义 | 当前是否可测 |
|---|---|---|
| 解码成功率 | `inventory.decodable / total` | ✅ |
| URI 可解析率 | 事件 `video_uri` 能解析到真实文件的比例 | ✅ |
| 事件覆盖率 | manifest 中 asset 有对应事件的比例（按 purpose 分别统计） | ✅ |
| 关键帧时间误差 | `|actual_time - time|`，帧级定位精度 | ✅ |
| 片段时长误差 | `|片段实际时长 - (end-start)|`，检查派生片段是否错位 | ✅ |
| 回放导出时延 | 单事件导出片段 + 抽关键帧的墙钟耗时 | ✅ |
| 交互完整响应时延 | day6 现场研判的 `processing_ms`（文本模式） | ✅ |
| 首音时延 | 语音识别出第一个字到返回建议 | ❌ 需真机麦克风 |
| 事件召回率 | 违规片段被检出为违规的比例 | ❌ 检测未接入 |
| 误报率 | 相似正常片段被判为违规的比例 | ❌ 检测未接入 |

### 为什么召回率与误报率不给数

当前 `event_type` 直接取自数据集目录标签（`label_source=dataset_label`），区间来自人工
标注（`detector=manual_annotation`）。用同一份标签去算「召回」等于循环论证：无论算法
好坏都会得到 1.0。因此 `metrics.json` 里这两项是 `null` + `detector_not_connected`，
而不是填一个好看的数。接入检测模型后按同一份 manifest 重算即可。

## 复跑

```powershell
cd D:\factory-safety-agent
$env:PYTHONIOENCODING = 'utf-8'

python src\eval\build_manifest.py     # 生成清单并核对 sha256（数据集变更后必须重跑）
python src\eval\build_manifest.py --check   # 只校验：数据集是否仍与清单一致
python src\eval\metrics.py            # 全部指标（含回放时延，约 15 秒）
python src\eval\metrics.py --no-replay      # 跳过回放时延（约 2 秒）

# 第 6–10 天缺口补齐对应的验证脚本
python src\eval\boundary_cases.py --degraded-only   # 复用真实筛查结果，只重做受控退化变体
python src\eval\rule_version_cases.py               # v1/v2 时长门槛 + v3 许可要求
python src\eval\failure_branches.py                 # 7 类工具/服务失败
python src\eval\noise_robustness.py                 # 信噪比扫描 + 缺音频分支
python src\eval\protocol_acceptance.py              # MCP 协议级验收
python src\onsite_review\record_browser_evidence.py          # 把浏览器会话日志整理成验收记录
```

### 第 6–10 天补齐了什么

| 天 | 缺口 | 做了什么 | 证据文件 |
|---|---|---|---|
| 6 | 真机噪声 / 真实浏览器 / Nexent 联调 | 在真实浏览器里跑通双轮（文字输入）并记录 ready/firstAudio 时间；用 SNR 扫描与空转写验证缺音频分支；用标准库按 Nexent 客户端顺序验证 MCP 协议 | `src/onsite_review/evidence-browser.json`、`noise_robustness.json`、`protocol_acceptance.json` |
| 8 | 噪声/遮挡样例 | 筛查 57 段真实片段（亮度 100–124、遮挡代理 0、高频 39.3 峰值，**0 条命中阈值**），并从 0_te21 派生 occlusion/dark/blowout/noise 四组变体，四组都被 day6 的 `judgeable()` 判为不可判读 | `boundary_cases.csv/json`、`src/video_pipeline/out/review/boundary-degraded.jpg` |
| 9 | 新旧事件视频 | 同一原片 3.0s / 7.5s 两段区间对照：v1 都告警，v2 只有 7.5s 告警；v3 日期另要求作业许可 | `rule_version_cases.csv/json`、`src/video_pipeline/out/clips/rule_versions/` |
| 10 | 工具失败分支 | 真实 d2 服务 + 4 个故障桩，7 类失败全部归 `tool_failed` 或 `not_found`，下游一律 `review_required` 且 `decision=None` | `failure_branches.json` |

**仍未验证（环境限制）**：真机麦克风与噪声下的 ASR 准确率（无输入设备、无 funasr/SenseVoice）、
Nexent 平台侧绑定与对话（需平台账号）。这两项在 `noise_robustness.json` 与
`protocol_acceptance.json` 里以 `null` + 原因记录，不填数字。

数据集换位置时设 `DATASET_ROOT`，见 [src/video_pipeline/README.md](../video_pipeline/README.md)。

## 与 A / C 侧的衔接

- A 侧（`src/history_trace/`）原先的 `evaluation-lock.json` 保留为变更记录，但**以
  `manifest.csv` 为准**；`build_manifest.py` 每次都会核对它的 sha256。
- C 侧脚本读事件真源 `src/video_pipeline/out/events.json`，`A` 的事件 ID 与 `manifest.csv`
  的 `event_id` 列一一对应，交接用同一串 ID 核对。

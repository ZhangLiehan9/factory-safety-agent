# 音视频侧评测

统一清单与指标口径。**所有数字都可由本目录脚本复跑得到**，不手填。

## 目录

| 文件 | 作用 |
|---|---|
| `manifest.csv` | 唯一评测清单（18 条，按 `purpose` 分两类），由脚本生成，不手改 |
| `build_manifest.py` | 合并 `m1_work/samples.csv` 与 `week2/evaluation-lock.json`，逐条核对 sha256 |
| `metrics.py` | 按清单计算指标，输出 `metrics.json` 与 `METRICS.md` |
| `metrics.json` / `METRICS.md` | 最近一次运行的原始数据与可读报表 |

## 两套清单为什么合成一份

原先存在两套互不相干的清单，D12 统计召回率时会给两个不同分母：

| 来源 | 条数 | 内容 | 问题 |
|---|---|---|---|
| `m1_work/samples.csv` | 6 | 主案例：有区间、有角色、有人工复核签字 | 与 A 侧锁定清单不重叠 |
| `week2/evaluation-lock.json` | 12 | `0_te10–15` + `4_te10–15`，只有 sha256 | 没有区间与事件，无法单独算指标 |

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

python eval\build_manifest.py     # 生成清单并核对 sha256（数据集变更后必须重跑）
python eval\build_manifest.py --check   # 只校验：数据集是否仍与清单一致
python eval\metrics.py            # 全部指标（含回放时延，约 15 秒）
python eval\metrics.py --no-replay      # 跳过回放时延（约 2 秒）
```

数据集换位置时设 `DATASET_ROOT`，见 [m1_work/README.md](../m1_work/README.md)。

## 与 A / C 侧的衔接

- A 侧（`week2/`）原先的 `evaluation-lock.json` 保留为变更记录，但**以
  `manifest.csv` 为准**；`build_manifest.py` 每次都会核对它的 sha256。
- C 侧脚本读事件真源 `m1_work/out/events.json`，`A` 的事件 ID 与 `manifest.csv`
  的 `event_id` 列一一对应，交接用同一串 ID 核对。

# 车间安全资产认知智能体

> [初赛作品与复现说明](prelim/README.md) · [开发设计文档](prelim/开发设计文档.pdf) · [Nexent 实机复测](prelim/Nexent复测/复测说明.md)

把车间录像、设备台账、作业工单和安全规程接成一条可检索、可关联、可复核的证据链：
从视频里发现候选事件，给出事件卡与原片区间，再由智能体查当时的设备、授权与规则，
最后支持现场语音追问与历史溯源。

本文件说明仓库结构与复跑方式。业务方案见
[车间安全资产认知智能体项目实施方案](<./车间安全资产认知智能体项目实施方案 (1).md>)，音视频分工与里程碑见 [音视频与交互任务与里程碑.md](./音视频与交互任务与里程碑.md)。

## 目录

| 目录 | 内容 | 主责 |
|---|---|---|
| `m1_work/` | **视频最小链路**：691 段解码清单、候选事件、关键帧、原片↔片段映射、按 `event_id` 回放、机位编码、人工复核 | 音视频（B） |
| `day4/` | 第 4 天现场自录音视频验收：中文转写、现场指代到设备、缺画面分支 | 音视频（B） |
| `day6/` | 第 6 天现场双轮研判与取帧演示服务 | 音视频（B） |
| `week2/` | 第二周联调：历史溯源 MCP、规则版本、发布记录、评测清单、回归 | 音视频（B） |
| `eval/` | **统一评测清单与指标**：18 条清单（主案例 6 + 感知集 12）、自动生成的指标报表 | 音视频（B） |
| `nexent-handoff/` | Nexent 联调交接：D1 冒烟服务、D2 巡检取证服务与 Skill | Nexent（A） |
| `neo4j-c-validation/` | 图谱取证验证：事件→图谱记录、原片播放服务 | 数据图谱（C） |
| `第3天-事件联调/`、`验收记录/` | 第 3–5 天事件联调与单机演示验收原始记录 | A/B/C |
| `知识库文本版/`、`*.cypher`、`*.xlsx`、`SOP_v*.docx` | C 侧模拟档案：SOP 两版、设备台账、工单、整改、图谱导入与验证查询 | 数据图谱（C） |
| `datasets/` | 原始数据（不入库，见 `DATASETS.md`） | — |

## 复跑

### 1 视频最小链路（M1，纯 CPU，无模型）

```powershell
$env:PYTHONIOENCODING = 'utf-8'
python m1_work\run_m1.py --require-review     # 清单 → 事件 → 回放 → 验收
python m1_work\play.py --list                 # 列出事件
python m1_work\play.py --event-id EVT-0_te21-001
python -m pytest tests -q
```

数据位置默认 `datasets/Video Dataset for Safe and Unsafe Behaviours/Safe and Unsafe
Behaviours Dataset`，换机器时设 `DATASET_ROOT` 即可，代码无需改动。详见
[m1_work/README.md](./m1_work/README.md)。

### 1.1 评测清单与指标

```powershell
python eval\build_manifest.py        # 生成/校验 18 条统一清单（含 sha256）
python eval\metrics.py               # 计算指标，写 eval/metrics.json 与 METRICS.md
```

指标按 `purpose` 分开报告：`main_case`（6 条，有区间与签字）与 `perception`
（12 条，只有目录标签）。当前实测：解码 691/691、事件 URI 可解析 6/6、
关键帧时间误差 p50 11.95 ms / max 21.7 ms、片段时长误差 p50 0.012 s。
**召回率与误报率未测**——区间来自人工标注，用目录标签算召回等于循环论证，
接入检测模型后按同一份清单重算。详见 [eval/README.md](./eval/README.md)。

第 6–10 天缺口的验证脚本也都在 `eval/`：

```powershell
python eval\boundary_cases.py --degraded-only   # 遮挡/光照/噪声样例
python eval\rule_version_cases.py               # 新旧规则版本对照
python eval\failure_branches.py                 # 工具失败分支（7 类）
python eval\noise_robustness.py                 # 信噪比 + 缺音频分支
python eval\protocol_acceptance.py              # MCP 协议级验收
python day6\record_browser_evidence.py          # 真实浏览器双轮会话记录
```

### 2 D2 巡检取证服务（仅标准库）

```powershell
python nexent-handoff\d2\server.py --bind 127.0.0.1 --port 18082
```

MCP 地址 `http://127.0.0.1:18082/mcp`，工具 `get_event_evidence`、
`lookup_applicable_rule`、`get_work_order`、`get_permit`。三个用例见
[nexent-handoff/README.md](./nexent-handoff/README.md)。

### 3 图谱取证与原片播放（需本地 Neo4j）

```powershell
$env:NEO4J_URI = 'bolt://127.0.0.1:7687'; $env:NEO4J_USER = 'neo4j'
$env:NEO4J_PASSWORD = '<本地密码>'
python neo4j-c-validation\sample_mcp.py
python neo4j-c-validation\sample_video.py     # http://127.0.0.1:18084/play
```

事件源默认读 `m1_work/out/events.json`（唯一真源），可用 `EVENTS_JSON` 覆盖。
详见 [neo4j-c-validation/README.md](./neo4j-c-validation/README.md)。

### 4 第 4 天现场验收（需 funasr / Tesseract / ultralytics）

见 [day4/README.md](./day4/README.md)，路径由 `day4/paths.py` 的环境变量控制。

## 事件卡契约

唯一真源是 `m1_work/out/events.json`（`schema_version` 1.1），关键约定：

- 时间一律用**原片时间**，`time_base=original_video`，派生片段记 `offset_from_original`；
- `event_id` 形如 `EVT-<原样本ID>-<序号>`，重跑不漂移；
- `video_uri` 用 `saferaw://<split>/<label_dir>/<file>`，与机器无关；
- `evidence_status` 区分 `sufficient` / `insufficient` / `not_found` / `tool_failed`；
- 画面可见事实（`facts`）与模型推断（`inferences`）分字段，`label_source` 标明标签来源；
- `camera_id` / `area_id` / `device_id` 来自 [m1_work/camera_map.json](./m1_work/camera_map.json)，已确认。

其他位置的 `events.json` 一律视为派生副本；需要新副本时从真源生成，不要手工维护。

## 数据与合规

- 原始视频、现场自录素材不入库；获取方式见 [DATASETS.md](./DATASETS.md) 与
  [下载说明.md](./下载说明.md)。
- 公开视频片段与模拟档案之间是**模拟关联**，不得表述为真实对应关系。
- 设备台账、工单、整改记录与两版 SOP 均为独立生成的模拟材料。
- 凭据只从环境变量读取，仓库内不保存密码。

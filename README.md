# 车间安全资产认知智能体

把车间录像、设备台账、作业工单与安全规程接成一条可检索、可关联、可复核的证据链：
从视频中定位候选事件并给出原片区间，由规则引擎按事发日判定适用 SOP 版本，智能体再
查当时的授权工单、作业许可与历史整改记录；支持现场语音追问与历史溯源。

> 业务档案（SOP、设备台账、工单、整改、许可）为课程设计**模拟数据**；公开视频与模拟
> 档案之间是**模拟关联**，不是真实企业记录。详见 [docs/data.md](./docs/data.md)。

## 能力与模块

| 模块 | 职责 |
|---|---|
| `src/safety_agent/media` | 数据集接入：`saferaw://` URI、解码、抽帧、片段导出、机位视角映射 |
| `src/safety_agent/events` | 事件真源（`data/events/events.json`）与事件卡派生 |
| `src/safety_agent/rules` | 规则引擎：SOP 版本选择、5 秒越界门槛、v3 检修许可 |
| `src/safety_agent/archive` | 模拟档案仓库与 SOP 版本审核/发布状态 |
| `src/safety_agent/review` | 现场研判：两轮追问、画面可判读性、缺证分支、取帧、会话 |
| `src/safety_agent/history` | 历史溯源：整改记录 → 历史事件 → 原片片段 |
| `src/safety_agent/graph` | Neo4j 图谱取证（可选） |
| `src/safety_agent/service` | 统一服务：HTTP API + MCP 工具 + 静态页面 |
| `evaluation/` | 评测清单、指标与 9 个验证场景（报告见 `evaluation/reports/`） |
| `tools/` | 档案、图谱脚本、知识库文本与标注复核工具 |
| `data/` | 标注、事件真源、模拟档案、图谱脚本、知识库文本、现场归档会话 |
| `docs/` | 架构、契约、数据、评测、运维与分工文档 |
| `deploy/nexent/` | Nexent 侧的 Skill 与提示词 |
| `deliverables/prelim/` | 初赛提交包（设计文档、Nexent 配置与复测材料） |

## 目录

```
factory-safety-agent/
├── src/safety_agent/        产品代码（见上表）
├── evaluation/              manifest.csv、scenarios/、reports/、assets/
├── tools/                   数据与文档生成器
├── data/
│   ├── annotations/         samples.csv（区间/角色/复核）、camera_map.json、evaluation-lock.json
│   ├── events/events.json   事件唯一真源
│   ├── archives/            模拟档案（SOP/台账/工单/整改/许可/来源清单）+ archive.json
│   ├── graph/               导入图谱、验证查询与增量更新流程的 Cypher
│   ├── knowledge_base/      供知识库上传的纯文本档案
│   └── sessions/            现场归档会话（含缺音频/缺画面分支）
├── deploy/nexent/           Skill 与提示词
├── docs/                    架构 / 契约 / 数据 / 评测 / 运维 / 分工
├── tests/                   pytest 用例（67 项）
├── deliverables/prelim/     初赛提交包
├── datasets/                原始视频（不入库，见 docs/data.md）
└── var/                     运行产物：frames、clips、runs、state（不入库）
```

## 快速开始

需要 Python 3.11+。安装依赖（`-e` 安装后可直接用 `safety-agent` 命令；不安装也可用
`PYTHONPATH=src python -m safety_agent`）：

```powershell
python -m pip install -e ".[dev]"
```

1. **构建证据产物**（视频清单 → 事件真源 → 片段映射）：

```powershell
python -m safety_agent build          # 全量 691 段（纯 CPU，无模型）
```

2. **启动统一服务**（HTTP API + MCP + 播放页，默认 `http://127.0.0.1:18080/`）：

```powershell
python -m safety_agent serve
# 浏览器打开 http://127.0.0.1:18080/ ；MCP 地址 http://127.0.0.1:18080/mcp
```

页面可直接完成两轮追问（如「为什么报警？」→「工单编号是 WO-20260310-01」）、历史溯源
（「以前怎样整改」）、原片片段回放与 SOP 版本审核。

3. **只查某个事件的原片与关键帧**：

```powershell
python -m safety_agent play --list
python -m safety_agent play --event-id EVT-0_te21-001
```

## 验证

```powershell
python -m pytest tests -q                       # 单元与接口回归
python evaluation/build_manifest.py --check     # 18 条清单 sha256 校验
python evaluation/scenarios/locate.py --require-review
python evaluation/scenarios/rule_versions.py
python evaluation/scenarios/boundary.py --degraded-only
python evaluation/scenarios/noise_robustness.py
python evaluation/scenarios/mcp_protocol.py
python evaluation/scenarios/failure_branches.py
python evaluation/scenarios/interaction.py
python evaluation/metrics.py                    # 汇总指标 -> evaluation/reports/
```

当前实测（2026-12-15，Windows 11 / 16 线程 / 纯 CPU）：解码 691/691、事件 URI 可解析
6/6、关键帧时间误差 p50 11.95 ms / max 21.7 ms、片段时长误差 p50 0.012 s、回放导出
p50 2487.2 ms、文本模式完整响应 195/180 ms。**召回率与误报率未测**（检测模型未接入，
用目录标签算召回等于循环论证），首音时延与噪声下 ASR 准确率需真机复测。口径与明细见
[docs/evaluation.md](./docs/evaluation.md) 与 `evaluation/reports/`。

## 事件卡与接口

事件真源是 `data/events/events.json`（`schema_version` 1.1），事件卡由真源 + 模拟档案
推导，不手写第二份。字段约定、HTTP API 与 MCP 工具清单见
[docs/contracts.md](./docs/contracts.md)；部署与环境变量见
[docs/operations.md](./docs/operations.md)。

## 数据与合规

- 原始视频不随仓库分发：默认读取 `datasets/Video Dataset for Safe and Unsafe
  Behaviours/Safe and Unsafe Behaviours Dataset`，换机器时设置
  `SAFETY_AGENT_DATASET_ROOT`（兼容旧名 `DATASET_ROOT`）。
- 视频来自公开数据集 Mendeley xjmtb22pff（CC BY 4.0，按官方数据卡）；正式提交前核对来源页。
- 设备台账、工单、整改记录、作业许可与两版 SOP（及 v3 候选）均为独立生成的模拟材料。
- 凭据只从环境变量读取，仓库内不保存密码。

## 文档

- [docs/architecture.md](./docs/architecture.md) — 系统设计、模块边界与数据流
- [docs/contracts.md](./docs/contracts.md) — 事件卡 schema、HTTP API、MCP 工具、环境变量
- [docs/data.md](./docs/data.md) — 数据集、标注与模拟档案
- [docs/evaluation.md](./docs/evaluation.md) — 评测口径、场景与结果
- [docs/operations.md](./docs/operations.md) — 安装、运行、Nexent 接入、故障排查
- [docs/team.md](./docs/team.md) — 分工说明

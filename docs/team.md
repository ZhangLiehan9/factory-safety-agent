# 分工

> 本文只保留角色与交付边界，不含开发过程记录。

| 角色 | 负责范围 | 主要交付 |
|---|---|---|
| 智能体与平台（A） | Nexent 平台配置、Agent 与知识库、MCP 接入与复测 | `deploy/nexent/`（Skill、提示词）、`deliverables/prelim/`（设计文档、Nexent 配置与复测材料） |
| 音视频与交互（B） | 视频证据定位、现场研判服务、历史溯源、统一服务与评测 | `src/safety_agent/{media,events,review,history,service}`、`evaluation/`、`tests/` |
| 数据与知识图谱（C） | 模拟档案、SOP 版本与本体更新、Neo4j 图谱、知识库文本 | `data/archives/`、`data/graph/`、`data/knowledge_base/`、`src/safety_agent/{archive,rules,graph}`、`tools/` |

## 协作约定

- 事件 ID 一律用 `EVT-<原样本ID>-001`，跨模块引用同一串 ID（`data/events/events.json` 为真源）。
- 模拟档案改动后重新运行 `tools/` 下生成器并刷新 `data/archives/archive.json`，
  再跑 `tests/` 与 `evaluation/` 确认无回归。
- 新增工具或接口须同步更新 [contracts.md](./contracts.md)；新增环境变量须保留旧名回退。
- 对外材料保持数据纪律：模拟档案与公开视频为模拟关联；未测指标不填数。

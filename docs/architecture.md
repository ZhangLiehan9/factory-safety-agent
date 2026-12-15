# 架构

## 目标

把「视频证据 → 事件与区间 → 规则判定 → 档案核查（工单/许可/整改）→ 现场问答」串成
一条可定位、可复核、可评测的证据链。所有结论必须能追溯到原片时间区间与模拟档案记录；
证据不足时只报缺项、不给结论。

## 模块边界

```
                 ┌──────────────────────────── media ─────────────────────────────┐
   数据集 video ─┤ uri：saferaw:// ↔ 绝对路径   decode：探测/解码/片段导出          │
                 │ inventory：清单与元数据       extract：关键帧与区间            │
                 │ play：按 event 回放片段       views：机位视角与 camera/area 映射│
                 └───────────────┬───────────────────────────────────────────────┘
                                 │ 构建（python -m safety_agent build）
                                 ▼
   data/events/events.json  ◄── events.build（标注区间 + 数据集标签）
                                 │
                                 ▼
        events.cards（由真源 + archive 推导事件卡：pending / 工单 / 规则）
                                 │
    ┌────────────┬───────────────┼─────────────────┬───────────────┐
    ▼            ▼               ▼                 ▼               ▼
  rules       archive          history           graph          review
  SOP 版本     SOP/工单/整改/   整改记录→历史事件    Neo4j 取证     会话/可判读性/
  时长/许可    许可/发布状态     →原片片段         （可选）        缺证分支/取帧
    └────────────┴───────────────┼─────────────────┴───────────────┘
                                 ▼
                    service：HTTP API + MCP 工具 + 页面
```

| 模块 | 目录 | 说明 |
|---|---|---|
| `media` | `src/safety_agent/media/` | 与「视频文件」直接相关的一切；`uri` 负责与机器无关的 `saferaw://` 定位 |
| `events` | `src/safety_agent/events/` | `build` 生成事件真源；`model` 校验；`store` 读取；`cards` 派发事件卡 |
| `rules` | `src/safety_agent/rules/` | 唯一规则引擎：版本选择、通道 5 秒门槛、许可要求、必查证据 |
| `archive` | `src/safety_agent/archive/` | 只读仓库（`data/archives/archive.json`）与发布状态（`Releases`） |
| `review` | `src/safety_agent/review/` | `judge` 可判读性、`sessions` 实时/归档会话、`service` 研判与对话路由 |
| `history` | `src/safety_agent/history/` | 设备 → 历史事件与整改措施；缺原片时如实标记 `available=false` |
| `graph` | `src/safety_agent/graph/` | Neo4j 查询客户端；未配置或失败返回状态，不抛异常 |
| `service` | `src/safety_agent/service/` | `context` 装配、`http_app` 路由、`tools` 工具实现、`mcp_server` 注册、`files` Range 下发 |

## 数据流

1. **构建**：`media.inventory` 遍历数据集 → `events.build` 按 `data/annotations/samples.csv`
   的区间与角色产出 6 条事件（`EVT-<原样本ID>-001`）与 18 张关键帧 → `pipeline.export_clips`
   导出片段并写 `var/artifacts/mappings/clip_map.csv`。
2. **事件卡**：运行时由 `events.cards.build_cards` 读「事件真源 + 模拟档案」推导；
   `pending` 的规则是显式的（见 `events/cards.py`）：
   - 画面缺证（`sample_role=insufficient` 或 `target_not_judgeable`）→ `judgeable_video`
   - 同机位安全反例（`similar_negative`）→ 空，状态 `no_alert`
   - 正例且缺授权工单 → `authorization_work_order`
   - 正例且有工单 → `confirmed_crossing` + `confirmed_crossing_duration`
3. **规则**：`rules.channel_rule` 只决定通道门槛（v1.0 即告警 / v2.0 超 5 秒告警）；
   `rules.select_version` 决定整体 SOP 版本（v3.0 需「已发布」且日期 ≥ 2026-04-01）；
   `rules.rule_summary` 供 `check_rule` 与权限校验使用。
4. **研判**：`review.service.ReviewService.turn` 取当前轮画面（摄像头图片或原片 replay），
   用 `judge.judgeable` 做画面可判读性检查，按文本解析设备/工单线索，返回事件卡、缺失项、
   回复文本与 `processing_ms`；会话保存在内存并写 `var/runs/audit.jsonl`。
5. **对话路由**：`ask` 判断历史类问句（以前/历史/整改/类似/上次）→ `history.trace`；
   其余走 `turn` 并按问句内容标记路由（巡检 / 现场研判）。
6. **服务**：`http_app.create_app` 挂载 `/api/*`、`/play`、`/videos/*`，并把 FastMCP
   的 `streamable_http_app()` 挂在根路径下（实际端点为 `/mcp`）。

## 关键设计决策

| 决策 | 理由 |
|---|---|
| 事件真源只有 `data/events/events.json`，事件卡程序化推导 | 原先手写 `cards.json` 与第二份 `fixtures/events.json` 会漂移；派生逻辑与 `pending` 规则集中在一处 |
| 两套规则实现合并为 `rules.sop` | 原先通道门槛（v1/v2）与许可（v3）分散在两个模块，`missing` 语义不一致 |
| 四个 MCP 服务与两个 FastAPI 应用合并为一个服务 | 原先端口 18081–18091 各自为政；统一后只有一个上下文、一套会话与审计 |
| 模拟档案先由 `tools/` 生成，运行时读 `archive.json` | 运行时摆脱 openpyxl/python-docx；档案生成与运行解耦 |
| D2 的演示事件改名并入正式事件 | 原先 `D2-OLD/NEW/MISSING`、`AREA-D2-DEMO` 与正式 SOP 日期冲突；现在用 `EVT-*` + `AREA-A` + 正式生效日 |
| 补一份模拟作业许可（`data/archives/作业许可.csv`） | 让 `get_permit` 的命中 / 不匹配 / 未找到三条分支可测 |
| 现场归档会话统一放 `data/sessions/`、会话号改 `SITE-*` | 与实时会话共用 `get_session_observation`；不再保留按天命名 |
| 运行产物统一在 `var/` | `data/` 只放入库的标注、真源、档案与报告；源码树保持干净 |
| 旧工具名与环境变量保留一层别名 | 兼容既有 Nexent 配置与脚本，同时文档只推荐新名 |

## 目录与依赖方向

- 依赖方向严格单向：`media` → `events` → `rules`/`archive` → `review`/`history`/`graph` → `service`；
  `rules` 不依赖 `archive`，`service` 只做装配。
- `tools/`、`evaluation/` 与 `tests/` 位于包外，通过 `sys.path` 或 editable 安装引用 `safety_agent`。
- `data/archives/archive.json` 与 `data/events/events.json` 是运行时的两个只读输入；
  `var/` 下全部可重建（`python -m safety_agent build`）。

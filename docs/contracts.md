# 契约

## 事件真源与事件卡

**真源**：`data/events/events.json`（`schema_version` 1.1，由 `python -m safety_agent build` 生成）。

| 字段 | 说明 |
|---|---|
| `event_id` | `EVT-<原样本ID>-001`，重跑不漂移 |
| `asset_id` / `original_sample_id` | `VID-SAFE-0_te21` / `0_te21` |
| `video_uri` | `saferaw://<split>/<label_dir>/<file>`，与机器无关 |
| `start_time` / `end_time` | 原片时间（秒），`time_base=original_video`，`offset_from_original=start_time` |
| `evidence_status` | `sufficient` / `insufficient` / `not_found` / `tool_failed` |
| `insufficient_reason` | 如 `detector_not_connected`、`target_not_judgeable` |
| `sample_role` | `positive` / `similar_negative` / `insufficient` |
| `camera_id` / `area_id` / `device_id` / `view_group` | 机位映射（`data/annotations/camera_map.json`） |
| `facts` / `inferences` | 可见事实与模型推断分字段；`label_source` 标明标签来源 |
| `keyframes[]` | `{time, actual_time, path, status}`；`path` 相对仓库根（`var/frames/...`，可重建） |
| `annotation_review` | `{status, reviewed_by, reviewed_at, note}`，来自 `data/annotations/samples.csv` |

**事件卡**（`GET /api/case/{event_id}`）：由真源 + 模拟档案推导，字段：

```json
{
  "status": "review_required",
  "event_id": "EVT-0_te21-001",
  "camera_id": "CAM-A01",
  "device_id": "DEV-A01",
  "observations": ["人员沿绿色安全通道区域行走"],
  "evidence": {"asset_id": "VID-SAFE-0_te21", "source_uri": "saferaw://...",
               "start_ms": 1000, "end_ms": 8500, "time_base": "original_video",
               "playback_url": "http://127.0.0.1:18080/play?uri=...&start=1.0&end=8.5"},
  "rule": {"version": "v2.0", "clause": "第 1 条", "effective_on": "2026-01-01",
           "simulated": true, "trigger": "confirmed_crossing_longer_than_5_seconds",
           "original": "SOP_v2.0.docx"},
  "work_order_id": "WO-20260310-01",
  "pending": ["confirmed_crossing", "confirmed_crossing_duration"],
  "work_order_original": "工单记录.xlsx#WO-20260310-01"
}
```

`pending` 取值：`confirmed_crossing`、`confirmed_crossing_duration`、`authorization_work_order`、
`judgeable_video`；研判回复的 `missing` 还会出现 `clear_frame`、`speech`、`target`、
`order_check`、`event_time`、`verify_camera_target`。

## HTTP API（默认 `http://127.0.0.1:18080`）

| 方法与路径 | 说明 |
|---|---|
| `GET /` | 研判与溯源页面 |
| `GET /play?uri=<saferaw URI>&start=&end=` | 原片播放页（自动停在事件区间末尾） |
| `GET /videos/<相对路径>` | 原片文件（校验在数据集根内，仅 mp4，支持 Range 206） |
| `POST /api/turn` | 一轮研判。请求：`{sid?, event, text, start, at, end, mode, source, ms?, image?}`；`source=replay` 仅对主事件绑定原片，`ms` 必须落在事件区间（否则 422） |
| `POST /api/ask` | 对话路由：历史类问句走溯源，其余等同 `/api/turn` 并附加 `route` |
| `GET /api/frame/{sid}` | 最近一轮关键帧（JPEG） |
| `POST /api/timing` | 记录浏览器时延：`{sid, turn, asr, ready, firstAudio?, tts?}` |
| `GET /api/case/{event_id}` | 事件卡；未知事件返回 `{"status": "not_found"}` |
| `GET /api/clip/{asset}` | 历史片段（如 `0_te22`），支持 Range |
| `GET /api/sop/{version}` | SOP 文本（`1/2/3` 或 `v1.0`）；来自 `data/knowledge_base/` |
| `POST /api/review` | 不带 `decision`：返回 v3 候选对比；带 `decision/actor/reason`：写审核记录（已发布再次接受返回 409） |
| `GET /api/versions` | `{audit: [...], regression: [rule_summary(2025-06-10/2026-03-10/2026-04-10)]}` |
| `GET /api/health` | 健康检查 |
| `/mcp` | MCP Streamable HTTP（JSON-RPC over POST，`Accept: application/json, text/event-stream`） |

错误码：`409` 事件/会话无效或对象变更、`422` 关键帧不在采集窗口、`404` 未知事件/文件。

## MCP 工具

统一 JSON 结构：`{"status": "ok"|"not_found"|"not_configured"|"error"|"review_required",
"facts": {...}, "evidence": [...], "is_simulated": true}`。

| 工具 | 参数 | 返回要点 |
|---|---|---|
| `get_event_evidence` | `event_id` | 事件事实（`event_type/area_id/device_id/camera_id/observations/graph`）+ 原片 `{asset_id, source_uri, start_ms, end_ms, time_base, playback_url}` |
| `lookup_applicable_rule` | `event_type, area_id, occurred_at`（含时区） | `rule_version(v1.0/v2.0/v3.0)`、`clause_id`、`clause_title`、`required_evidence`（v3 AREA-A 含 `permit`） |
| `get_work_order` | `device_id, area_id, occurred_at` | 授权窗口内的模拟工单（命中 `WO-*`；缺工单返回 `not_found`） |
| `get_permit` | `work_order_id, area_id, occurred_at` | 模拟许可（`valid` 且在有效期与区域匹配才命中） |
| `get_session_observation` | `session_id` | `{status, source: live|archive, session, evidence}`；实时会话返回当前记录，归档会话含 `SITE-*` 与缺证分支 |
| `trace_history` | `event_id` | `{items: [{id, device, asset, action, start, end, kind, clause, date, available, local_playback, path}], notice, is_simulated}` |
| `check_rule` | `day, area, job` | 规则汇总：`version, version_no, day, area, job, check_permit, missing, source, v3_published, notice` |

**兼容别名（已弃用，保留一层）**：`get_event_evidence_d3`、`get_session_observation_d4`、
`resolve_referent_d4`、`get_session_observation_d6`。新代码请用正式工具名。

## 环境变量

新名称以 `SAFETY_AGENT_` 为前缀，旧名称继续读取（按顺序回退）：

| 新名称 | 兼容旧名 | 默认 | 说明 |
|---|---|---|---|
| `SAFETY_AGENT_DATASET_ROOT` | `DATASET_ROOT` | `datasets/Video Dataset .../Safe and Unsafe Behaviours Dataset` | 数据集根 |
| `SAFETY_AGENT_TEST_VIDEO_DIR` | `SAFE_VIDEO_TEST_DIR`、`D6_SAFE_TEST`、`SAFE_VIDEO_ROOT`、`SAFE_TEST_ROOT` | `<dataset>/test` | 原片 test 目录 |
| `SAFETY_AGENT_EVENTS_JSON` | `EVENTS_JSON` | `data/events/events.json` | 事件真源路径 |
| `SAFETY_AGENT_VAR_DIR` | — | `var/` | 运行产物目录 |
| `SAFETY_AGENT_DATA_DIR` | — | `data/` | 数据目录 |
| `SAFETY_AGENT_HOST` / `SAFETY_AGENT_PORT` | — | `127.0.0.1` / `18080` | 服务地址 |
| `SAFETY_AGENT_BASE_URL` | — | `http://<host>:<port>` | 播放/回放链接前缀 |
| `NEO4J_URI` / `NEO4J_USER` / `NEO4J_PASSWORD` / `NEO4J_DATABASE` | — | 无 | Neo4j 取证；未配置返回 `not_configured` |

## 兼容策略

- 旧工具名保留一个版本周期，返回旧结构或新结构（`get_session_observation_d4`、
  `resolve_referent_d4` 保持旧 `{status, facts, evidence}` 形状）。
- 旧环境变量全部可继续使用；新文档只推荐 `SAFETY_AGENT_*`。
- 评测口径不变：`main_case` 与 `perception` 分开报告；召回率/误报率保持 `null` +
  `detector_not_connected`，不填数。

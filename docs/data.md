# 数据

## 原始视频（不入库）

- 来源：Mendeley Data `xjmtb22pff` — *Video Dataset for Safe and Unsafe Behaviours*，
  官方 **test** 划分保持 test 属性；许可按官方数据卡为 CC BY 4.0（正式提交前再核对来源页）。
- 本地位置：`datasets/Video Dataset for Safe and Unsafe Behaviours/Safe and Unsafe Behaviours Dataset/<split>/<label_dir>/*.mp4`，
  可用 `SAFETY_AGENT_DATASET_ROOT`（兼容 `DATASET_ROOT`）覆盖。
- 规模（`var/artifacts/video_inventory.json` 实测）：**691 段**，test 125 / train 566，
  全部 1920×1080、**无音轨**；容器标称帧率 25 fps，实际有效帧率约 23–25.1 fps，
  时间换算一律用 `effective_fps = nb_frames / duration`。

| label_dir | 段数 | 语义 |
|---|---:|---|
| `0_safe_walkway_violation` | 210 | 通道越界（不安全） |
| `1_unauthorized_intervention` | 108 | 未授权介入 |
| `2_opened_panel cover` | 142 | 面板开启（不安全） |
| `3_carrying_overload_with_forklift` | 56 | 叉车超载搬运 |
| `4_safe_walkway` | 75 | 通道正常通行（安全） |
| `5_authorized_intervention` | 38 | 授权介入 |
| `6_closed_panel_cover` | 32 | 面板关闭（安全） |
| `7_safe_carrying` | 30 | 安全搬运 |

数据集**没有**相机/区域/设备标注，机位与区域编码来自项目内部约定（见下）。

## 标注（`data/annotations/`）

| 文件 | 内容 |
|---|---|
| `samples.csv` | 6 条主案例：`asset_id, split, label_dir, sample_role(positive/similar_negative/insufficient), start_time, end_time, note(可见事实), review_status, reviewed_by, reviewed_at, review_note` |
| `camera_map.json` | 视角组 → `camera_id/area_id/device_id`；面板类 label_dir 映射；未登记资产说明。来源 `data/archives/机位编码映射_待确认.csv`，状态 `confirmed` |
| `evaluation-lock.json` | 感知评测集 12 条（`0_te10–15`、`4_te10–15`）的 sha256 锁定值；无区间、无事件 |

主案例机位：`V4 = 0_te21 / 4_te5 / 4_te6 → CAM-A01/DEV-A01`；`V2 = 0_te23 → CAM-A02/DEV-A02`；
`V3 = 0_te29 / 0_te16 → CAM-A03/DEV-A03`；面板类 `2_te12 → CAM-B01/AREA-B/DEV-B01`。

## 事件真源（`data/events/events.json`）

由 `python -m safety_agent build` 从 `samples.csv` + 数据集生成，6 条事件：
`EVT-0_te21-001、EVT-0_te23-001、EVT-4_te5-001、EVT-4_te6-001、EVT-0_te29-001、EVT-0_te16-001`。
它是**唯一真源**：事件卡、MCP 工具、档案、图谱与评测都引用同一串 ID。字段见
[contracts.md](./contracts.md)。

## 模拟档案（`data/archives/`）

> 全部为课程设计**模拟材料**；公开视频与模拟档案之间是**模拟关联**，不得表述为真实对应关系。

| 文件 | 内容 |
|---|---|
| `SOP_v1.0.docx` / `SOP_v2.0.docx` | 两版规程：v1.0（2025-01-01 生效）越界即告警；v2.0（2026-01-01）越界超 5 秒告警 |
| `SOP_v3.0.md` | 候选版本（2026-04-01 生效）：新增第 4 条 AREA-A 检修须核作业许可；需审核「接受」才发布 |
| `设备台账.xlsx` | 4 台设备（DEV-A01/A02/A03、DEV-B01）与区域、机位 |
| `工单记录.xlsx` | 6+1 条：0_te23 故意缺工单（业务缺证）、0_te29/0_te16 标注为画面缺证维度、含 v3 场景用 `WO-20260410-01` |
| `整改记录.xlsx` | 4 条历史链：EVT-H01→0_te21、EVT-H02→0_te23、EVT-H03→4_te5、EVT-H04→0_te22（同类样例） |
| `作业许可.csv` | 3 条模拟许可：有效（AREA-A）、区域不匹配（AREA-B）、已过期，供 v3 核验分支 |
| `来源清单.csv` | 事件→原片映射与元数据（时长/帧数/有效帧率/哈希/来源） |
| `event_id_映射对照.csv`、`机位编码映射_待确认.csv` | 追溯与编码映射表 |
| `releases.json` | 已接受的 v3 发布记录（种子；运行时审核写 `var/state/audit.json`） |
| `archive.json` | 运行时索引：SOP 条款、设备、工单、整改、许可、来源清单（由 `tools/build_archive_index.py` 生成） |

重新生成档案（需要 `openpyxl`、`python-docx`，装在 `[dev]`）：

```powershell
python tools/build_mock_archives.py    # 生成词表/档案/映射/许可（data/archives）
python tools/build_knowledge_base.py   # 生成 data/knowledge_base/*.md（含 SOP v3）
python tools/build_archive_index.py    # 刷新 data/archives/archive.json
python tools/build_cypher.py           # 生成 data/graph/导入图谱.cypher、验证查询.cypher
python tools/build_release_flow.py     # 生成 data/graph/更新流程图谱.cypher、更新流程验证查询.cypher
```

## 知识库文本（`data/knowledge_base/`）

6 份 Markdown：`SOP_v1.0.md`、`SOP_v2.0.md`、`SOP_v3.0.md`、`设备台账.md`、`工单记录.md`、
`整改记录.md`、`来源清单.md`（`设备台账` 等由 `tools/build_knowledge_base.py` 生成；
`SOP_v3.0.md` 从 `data/archives/SOP_v3.0.md` 复制）。供 Nexent 知识库上传使用。

## 图谱脚本（`data/graph/`）

`导入图谱.cypher`（8 类节点 + 关系，全 MERGE 幂等）、`验证查询.cypher`（Q1–Q8）、
`更新流程图谱.cypher`（Clause/SeedConcept/ChangeCandidate/ReviewRecord/ReleaseRecord/
IndustryStandard，纯追加）、`更新流程验证查询.cypher`（Q9–Q16）、`event_query.cypher`
（按 `$event_id` 查原片/工单/历史事件/整改/SOP 版本）。

## 现场归档会话（`data/sessions/`）

现场自录验收留下的会话观察：`SITE-ACC-A01`（DEV-A01）、`SITE-ACC-A02`（DEV-A02）、
`SITE-ACC-MISSING`（未见可判读标签）、`SITE-MISSING-AUDIO`（缺音频）、`SITE-MISSING-VIDEO`
（缺画面），以及 3 张关键帧。由 `get_session_observation` 读取。

## 运行产物（`var/`，不入库）

`var/artifacts/`（视频清单、views 缓存、片段映射）、`var/frames/`、`var/clips/`、
`var/degraded/`、`var/review/`（复核联系表）、`var/runs/`（`audit.jsonl` 与关键帧）、
`var/state/`（运行时审核状态）。全部可由 `python -m safety_agent build` 或服务运行重建。

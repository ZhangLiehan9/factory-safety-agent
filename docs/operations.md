# 运维与接入

## 安装

```powershell
python -m pip install -e ".[dev]"      # 核心依赖 + 测试/档案生成（openpyxl、python-docx）
# 可选：pip install -e ".[asr]"         # 现场自录验收需要 funasr/SenseVoice
# 可选：pip install -e ".[vision]"      # YOLO 误报检查需要 ultralytics/pytesseract
# 可选：pip install -e ".[neo4j]"       # Neo4j 图谱取证
```

不安装也可运行：在仓库根执行 `$env:PYTHONPATH = "src"`，再用 `python -m safety_agent ...`。

## 运行

```powershell
python -m safety_agent build                  # 全量构建（691 段，纯 CPU）
python -m safety_agent build --splits test    # 只跑 test 划分（125 段）
python -m safety_agent serve                  # 默认 127.0.0.1:18080
python -m safety_agent serve --port 18088     # 换端口
python -m safety_agent play --event-id EVT-0_te21-001
python -m safety_agent views --check          # 机位映射与本地聚类交叉校验
```

页面与端点：`http://127.0.0.1:18080/`（研判、溯源、SOP 维护），`/play?uri=saferaw://...&start=&end=`
（原片播放），`/mcp`（MCP）。

## 环境变量

见 [contracts.md](./contracts.md#环境变量)。常用：

```powershell
$env:SAFETY_AGENT_DATASET_ROOT = 'D:\path\to\Safe and Unsafe Behaviours Dataset'
$env:SAFETY_AGENT_PORT = '18080'
$env:SAFETY_AGENT_BASE_URL = 'http://127.0.0.1:18080'   # 影响 playback_url / local_playback
```

旧名称（`DATASET_ROOT`、`D6_SAFE_TEST`、`SAFE_VIDEO_ROOT`、`EVENTS_JSON` 等）仍然生效。

## Nexent 接入

1. 在能访问本机服务的环境注册 Streamable HTTP MCP，地址 `http://<部署地址>:18080/mcp`
   （远端平台不能直接用回环地址；容器访问宿主机需改写地址）。
2. 绑定工具（建议全选，或按角色选）：`get_event_evidence`、`lookup_applicable_rule`、
   `get_work_order`、`get_permit`、`get_session_observation`、`trace_history`、`check_rule`。
   旧工具名仍可调用，但新配置请用正式名。
3. 上传 Skill：`deploy/nexent/skills/inspection/SKILL.md`（巡检研判）、
   `deploy/nexent/skills/onsite/SKILL.md`（现场会话取帧与补证）；提示词见
   `deploy/nexent/prompts/agent-prompt.md`。
4. 知识库上传 `data/knowledge_base/` 下 7 个 Markdown（SOP v1/v2/v3、设备台账、工单记录、
   整改记录、来源清单）。v3 未发布前不影响工具判定——版本以 `check_rule` 返回为准。
5. 复测用例：
   - `EVT-0_te21-001`：有授权工单 `WO-20260310-01`；v2.0 需确认越界持续 >5 秒。
   - `EVT-0_te23-001`：故意缺业务工单（`authorization_work_order`）。
   - `EVT-0_te29-001` / `EVT-0_te16-001`：画面缺证（`judgeable_video`），不是业务缺证。
   - `EVT-4_te5-001` / `EVT-4_te6-001`：同机位安全反例。
   - 版本边界：`2025-12-31`→v1.0、`2026-03-10`→v2.0、`2026-04-10`→v3.0（需已发布）。
   - 许可：`WO-20260410-01` + `AREA-A` + `2026-04-10T09:00:00+08:00` → `PERMIT-20260410-01`。

## Neo4j（可选）

```powershell
$env:NEO4J_URI = 'bolt://127.0.0.1:7687'; $env:NEO4J_USER = 'neo4j'
$env:NEO4J_PASSWORD = '<本地密码>'
```

在空库中导入 `data/graph/导入图谱.cypher` 后逐条执行 `验证查询.cypher`；增量本体更新用
`更新流程图谱.cypher` 与 `更新流程验证查询.cypher`（纯追加、幂等、无 DELETE）。
未配置或连不上时 `get_event_evidence` 的 `facts.graph.status` 为 `not_configured` / `error`。

## 现场自录验收（可选）

需要服务器上的三段录制（`evaluation/scenarios/onsite/` 下的 `cases.json` 描述了它们）与
SenseVoice 模型：

```powershell
$env:D4_TALK = 'D:\models\qwenVL_video_talk'                 # SenseVoice 模型目录
$env:SAFETY_AGENT_ONSITE_RECORDINGS = 'D:\onsite\recordings'  # video1/2/3.mp4
cd evaluation/scenarios/onsite
python acceptance.py                                          # 输出到 evaluation/reports/onsite
```

`acceptance.py` 会把会话写入输出目录；若要用 `get_session_observation` 查询新会话，
把生成的会话文件放到 `data/sessions/`（或让 MCP 指向同一目录）。

## 故障排查

| 现象 | 原因与处理 |
|---|---|
| `ModuleNotFoundError: safety_agent` | 没有 `pip install -e .` 也没设 `PYTHONPATH=src` |
| `缺少视频清单，请先运行 python -m safety_agent build` | 评测/指标需要 `var/artifacts`；先构建 |
| `数据集根目录不存在` | 设置 `SAFETY_AGENT_DATASET_ROOT` 指向 `Safe and Unsafe Behaviours Dataset` |
| `mcp` 导入失败 / `serve` 起不来 | 需要 `mcp>=1.0,<2`；本机之前曾因旧 starlette 冲突降级 `starlette==0.41.3` |
| 页面无法播放原片 | `/videos/*` 只允许数据集根内 mp4；检查 `SAFETY_AGENT_DATASET_ROOT` 与事件 `video_uri` |
| 无 ffmpeg 时片段导出较慢 | 自动降级 OpenCV 重编码（`codec=mp4v`），返回中标注 `backend` |
| 审核接口返回 409 | v3 候选已被接受发布，禁止重复生效；或审核人/理由为空/文档不是 v3 候选 |
| `views --check` 报差异 | `0_te30/0_te31` 边界样例与未登记片段属于已知差异，归属以 `camera_map.json` 为准 |

## 不变量

- `data/events/events.json` 是唯一事件真源；不要手工维护第二份事件卡。
- 不把公开视频与模拟档案说成真实对应；所有业务返回都带 `is_simulated` 或模拟声明。
- 凭据只从环境变量读取；仓库内不保存密码。
- 证据不足时只报缺项（`review_required` + `missing`），不出结论。

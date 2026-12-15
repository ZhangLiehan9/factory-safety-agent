# C 侧图谱与取证验证环境

从服务器（2026-12 部署）合入的第 3–5 天验证用脚本，用于校验「给定 `event_id`
能同时取回原片区间与图谱记录」。业务档案与图谱导入脚本以 `data/` 下的 C 侧交付物为准。

## 文件

| 文件 | 作用 |
|---|---|
| `server.py` | 取证 MCP 服务（`get_event_evidence`、`lookup_applicable_rule`、`get_work_order`、`get_permit`），事件与图谱记录合并返回 |
| `sample_mcp.py` | 图谱查询最小示例，验证 Cypher 与事件卡字段的对应关系 |
| `sample_video.py` | 本机原片 HTTP 服务，供播放器按时间区间跳转 |
| `sample_player.html` | 播放页面，接收 `start`/`end` 参数定位原片 |
| `event_query.cypher` | 按 `$event_id` 同时查原片、工单、历史事件、整改记录与 SOP 版本 |

图谱导入与人工验证查询在 [../../data/graph/导入图谱.cypher](../../data/graph/导入图谱.cypher)、
[../../data/graph/验证查询.cypher](../../data/graph/验证查询.cypher)；`EVT-001..006` 与 `EVT-<原样本>-001` 的
对应关系见 [../../data/archives/event_id_映射对照.csv](../../data/archives/event_id_映射对照.csv)。

## 数据来源（不存副本）

本目录**不再保留 `events.json`**：服务器上的那份是旧副本（`camera_id=UNKNOWN`、
`review_status=pending`），与本仓库唯一真源不一致。脚本默认读取
仓库内唯一真源 `src/video_pipeline/out/events.json`，需要时用环境变量覆盖：

```powershell
$env:EVENTS_JSON = 'D:\factory-safety-agent\src\video_pipeline\out\events.json'
$env:NEO4J_URI    = 'bolt://127.0.0.1:7687'
$env:NEO4J_USER   = 'neo4j'
$env:NEO4J_PASSWORD = '<本地密码>'
$env:NEO4J_DATABASE = 'neo4j'
$env:ICT_VIDEO_BASE_URL = 'http://127.0.0.1:18083'
$env:SAFE_TEST_ROOT = 'D:\factory-safety-agent\datasets\Video Dataset for Safe and Unsafe Behaviours\Safe and Unsafe Behaviours Dataset'
python src\neo4j_validation\sample_mcp.py
```

凭据一律从环境变量读取，仓库内不保存任何密码。`DATASETS.md` 记录了原始数据来源。

## 未合入的内容

服务器上的 `neo4j-ict/`（627 MB 的 Neo4j 4.4 运行时 + 数据存储 + `credentials.env`）
**没有**进入仓库：二进制存储无法审查，且含凭据。复现图谱请用 `data/graph/导入图谱.cypher` 在本地 Neo4j 实例重建。

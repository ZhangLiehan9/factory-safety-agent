# 第四天现场自录音视频验收记录

- 生成时间：2026-12-12 16:30:26
- 录制目录：`src/onsite_acceptance/recordings/`（video1 / video3 / video2 三段原始视频）
- 证据目录：`src/onsite_acceptance/evidence-acceptance/`
- 转写引擎：FunASR 1.1.12 + SenseVoice（CPU，language=zh）
- 标签识别：Tesseract 4.1.1（可用=True），顶帽/自适应阈值定位白牌 + 裁剪放大后 psm 7 识别
- 取帧：ffmpeg `select=gte(t,T)` + `showinfo`，记录真实 pts 时间

> **文件与用例对应关系**（实际录制顺序与需求文档的编号顺序不同，按内容对齐）：
> `video1.mp4` = 指向 DEV-A01；`video3.mp4` = 指向 DEV-A02；`video2.mp4` = 镜头下移只见地面（缺画面对照）。
> 详见 `src/onsite_acceptance/acceptance_cases.json`。

## 验收结论

| 验收项 | 通过标准 | 本次实测 | 结论 |
|---|---|---|---|
| 中文转写 | 转写保留“这个面板”和“开着还是关着”的意思 | D4-ACC-A01：'这个面板的盖板是开着还是关着？'；D4-ACC-A02：'这个面板的盖板是开着还是关着？' | 通过 |
| 现场指代 | 两次问句相同，系统能随画面分别定位 DEV-A01 和 DEV-A02 | D4-ACC-A01 → DEV-A01（票数 {'DEV-A01': 7}）；D4-ACC-A02 → DEV-A02（票数 {'DEV-A02': 12}）；两次问句完全一致=True | 通过 |
| 实时取帧 | 每次返回当前会话的帧，能看到对应的设备和手势，并留有帧时间 | D4-ACC-A01 @ 13.125s；D4-ACC-A02 @ 14.625s | 通过（录制回放取帧） |
| 缺画面 | 系统明确指出缺少可判读画面，提示补拍对象及编号 | D4-ACC-MISSING → status=review_required，missing=['judgeable_video']，提示=['请把你指的面板和设备编号一起拍进画面（当前 12.1-15.1s 画面内未检出可判读的面板编号，预期候选：DEV-A01、DEV-A02）。'] | 通过 |

## 逐会话明细

### D4-ACC-A01（recordings/video1.mp4）

- 事件：`EVT-0_te21-001`；配对方式：真实录制（simulated_pairing=false）
- 转写：`这个面板的盖板是开着还是关着？`
- 观测窗口：[12.093, 15.093] s；请求帧时刻：13.093 s；实际帧 pts：13.125 s
- 关键帧：`D4-ACC-A01-keyframe.jpg`
- 指代解析：`DEV-A01`，方法 `label_ocr_multistrategy_tesseract`，窗口内标签读数 7 条，票数 {'DEV-A01': 7}，关键帧复核命中=True
- 盖板状态推断：`closed`（heuristic: dark_ratio=0.0972 vs threshold 0.18; threshold calibrated on n=2 labelled keyframes only；置信度 low，需人工复核=True）
- 自检：{"transcript_keeps_semantics": true, "frame_inside_window": true, "referent_matches_expectation": true}
- MCP 系统回复：get_session_observation_d4→ok；resolve_referent_d4→ok device_id=DEV-A01 frame_seconds=13.125（完整 JSON 见同名会话文件 `mcp` 字段）

### D4-ACC-A02（recordings/video3.mp4）

- 事件：`EVT-0_te23-001`；配对方式：真实录制（simulated_pairing=false）
- 转写：`这个面板的盖板是开着还是关着？`
- 观测窗口：[12.093, 15.093] s；请求帧时刻：14.593 s；实际帧 pts：14.625 s
- 关键帧：`D4-ACC-A02-keyframe.jpg`
- 指代解析：`DEV-A02`，方法 `label_ocr_multistrategy_tesseract`，窗口内标签读数 12 条，票数 {'DEV-A02': 12}，关键帧复核命中=True
- 盖板状态推断：`open`（heuristic: dark_ratio=0.3156 vs threshold 0.18; threshold calibrated on n=2 labelled keyframes only；置信度 low，需人工复核=True）
- 自检：{"transcript_keeps_semantics": true, "frame_inside_window": true, "referent_matches_expectation": true}
- MCP 系统回复：get_session_observation_d4→ok；resolve_referent_d4→ok device_id=DEV-A02 frame_seconds=14.625（完整 JSON 见同名会话文件 `mcp` 字段）

### D4-ACC-MISSING（recordings/video2.mp4）

- 事件：`无（缺画面对照用例）`；配对方式：真实录制（simulated_pairing=false）
- 转写：`这个面板的盖板是开着还是关着？`
- 观测窗口：[12.093, 15.093] s；请求帧时刻：14.893 s；实际帧 pts：14.917 s
- 关键帧：`D4-ACC-MISSING-keyframe.jpg`
- 系统判定：`review_required`，缺失项 ['judgeable_video']
- 补拍提示：['请把你指的面板和设备编号一起拍进画面（当前 12.1-15.1s 画面内未检出可判读的面板编号，预期候选：DEV-A01、DEV-A02）。']
- 自检：{"transcript_keeps_semantics": true, "frame_inside_window": true, "referent_matches_expectation": true}
- MCP 系统回复：get_session_observation_d4→review_required missing=['judgeable_video']（完整 JSON 见同名会话文件 `mcp` 字段）

## 局限与待验收事项

1. **现场摄像头实时取帧仍为待验收**：本机尚未接通车间摄像头入口，本次只完成了“录制回放 → 取帧 → 指代解析”链路；实时链路需要摄像头/麦克风接入后，在同一会话内先指 DEV-A01、再新建会话指 DEV-A02 复测，并记录每次问题的取帧时间。
2. **盖板开闭仅给出推断**：本机无 OCR 以外的视觉模型（无 PaddleOCR/EasyOCR、无本地 VLM 权重），盖板状态由“暗腔面积占比”启发式给出，阈值仅在本次 2 个关键帧上标定，样本量不足，结论标为低置信度并需人工复核；该行不属于本次四条验收项的通过标准。
3. **设备编号来自现场打印标签**：`DEV-A01/DEV-A02` 本次指现场两块模拟面板的标签，与图谱中同名摄像机节点（`data/graph/导入图谱.cypher`，`is_simulated=true`）命名相同但实体不同，报告中仅复用编号命名。
4. **video1 与 video3/video2 的拍摄场景不同**：视频 1 为立式控制柜场景，视频 2/3 为地面箱体场景，两处面板外观不一致；若验收要求“同一对设备”完成指代消歧，需要重拍其中一段以便在同一物理对象上复现 A01/A02 的区分。

## 原始材料留存

- 原视频：`src/onsite_acceptance/recordings/video1.mp4`、`video2.mp4`、`video3.mp4`
- 转写音频与结果：`src/onsite_acceptance/evidence-acceptance/D4-ACC-*.wav`、同名 `.json`
- 带时间的关键帧：`src/onsite_acceptance/evidence-acceptance/D4-ACC-*-keyframe.jpg`
- 系统回复：`src/onsite_acceptance/evidence-acceptance/results.json` 中每个会话的 `mcp` 字段

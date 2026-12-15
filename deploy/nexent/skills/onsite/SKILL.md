---
name: workshop-onsite
description: 根据现场会话 ID 查询当前研判结果、关键帧、转写、模拟规则与补证项。
---

# 现场会话研判

用户询问报警原因、设备或工单时，先确认现场页面显示的 `session_id`；每轮先在现场页面提交
语音或文字，再调用 `get_session_observation(session_id)`。

- 返回 `status`、`source`（`live` 实时会话 / `archive` 现场归档会话）、`session` 与 `evidence`。
- `source=live` 时核对 `session.sid`、`event`、`turn` 与最新问题是否一致；不一致时请求重新采集。
- `source=archive` 时读取 `session.transcript`、`session.referent`（设备编号与票数）、
  `session.frame_actual_seconds`；缺证会话（`status=review_required`）只报 `missing` 与补拍提示。
- 引用 `card.observations`、`card.evidence` 原片区间与 `playback_url`、`rule` 版本条款、
  `card.work_order_id`（缺失为 `null`）与 `missing`。
- 明确区分摄像头画面、原片演示与原始事发画面；转写只是用户陈述。
- 工单编号匹配不证明授权有效；禁止从单帧推断越界持续时间；缺 `confirmed_crossing_duration`
  时必须说明需要连续画面复核。

查询失败或 `not_found` 时说明缺失并停止，不猜测。输出分三部分：已知事实、缺证项、
下一步补拍或补查建议，并保留人工复核提示。

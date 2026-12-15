---
name: onsite-audio-video-analysis
description: 根据第六天现场会话 ID 查询关键帧、转写、模拟规则和补证结果。
---
用户询问报警原因、设备或工单时，先确认现场页面显示的 session_id。每轮先在现场页面提交语音或文字，再调用 get_session_observation_d6(session_id)。核对 sid、event、turn 和最新问题，不一致时请求重新采集。查询失败或 not_found 时说明缺失并停止。
引用 card.observations、card.evidence 原片区间、rule 版本条款、card.work_order_original 和 missing。明确区分摄像头、演示回放与原始事发画面。转写仅为用户陈述。工单编号匹配不证明授权有效。禁止从单帧推断越界持续时间。分别说明已知事实、缺证、下一步补拍或补查建议，保留人工复核。

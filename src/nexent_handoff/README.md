# Nexent 联调交接

## 目录与版本

| 路径 | 说明 |
| --- | --- |
| `d1_mcp.py` | D1 连通性冒烟服务，只提供 `d1_ping`，返回 `D1-MCP-OK`。运行时需设置 `D1_BIND`（监听地址），端口固定 18081 |
| `d2/server.py` | **D2 巡检取证服务规范版**：支持 `--bind`/`--port`、线程化、协议版本协商与参数校验，返回值带 `is_simulated` 标记 |
| `d2/server_deployed_2026-12.py` | 2026-12 在服务器实际运行的精简版（`HTTPServer`、从 `D1_BIND` 取地址、端口 18082）。仅作部署留痕，复跑请用 `d2/server.py` |
| `d2/d2-inspection/SKILL.md` | D2 巡检 Skill，供 Nexent 上传绑定 |

两版 D2 服务实现同一契约（同样的 4 个工具、同样 3 个用例），差异：规范版可传参、并发、
严格校验参数并协商协议版本；部署版用例日期为 2026-11-20 / 11-24 / 11-25，规范版为
11-23 / 11-24，均围绕 2026-11-24 的规则版本边界，不影响用例语义。

## D1 平台验证

服务器 Nexent 已验证文本推理、d1_ping 调用、d1-mcp-smoke 同轮读取与调用和 Agent 导出。文本验收输出 D1-TEXT-OK 42。MCP 用 D1-001 调用 d1_ping 并返回 D1-MCP-OK。视觉附件复测尚待补。

## D2 巡检复跑

1. 进入 d2 目录，用普通用户运行 python3 server.py --bind <Nexent 后端可达的监听地址> --port 18082。传参前将占位地址换为实际值。服务使用 Python 标准库。
2. 在 Nexent 注册 workshop-safety-d2，地址填 http://<部署地址>:18082/mcp。绑定 get_event_evidence、lookup_applicable_rule、get_work_order、get_permit。
3. 将 d2-inspection 目录打包为 ZIP，上传后给独立的 D2 智能体绑定该技能。主模型沿用项目租户中的车间安全-总控推理。
4. 分别要求智能体读取 d2-inspection 并对下列事件执行巡检研判，展开工具调用详情核对返回。

| 用例 | 预期 |
| --- | --- |
| D2-OLD-001 | SOP v1，工单 WO-D2-OLD，跳过许可查询 |
| D2-NEW-001 | SOP v2，工单 WO-D2-NEW，许可 PERMIT-D2-NEW 有效 |
| D2-MISSING-001 | SOP v2，工单 WO-D2-MISSING，许可返回 not_found，事件卡标为待核验 |

原片证据来自 B 的 VID-SAFE-0_te23，区间 500–7000 ms。业务记录、区域和事发时间由本包提供模拟数据。此目录提供可重新启动的测试服务，团队共享平台现有实例的部署参数由维护人提供。

D2 Agent 导出已核对技能和四个工具绑定。新版有许可分支已有 Nexent 通过证据。归档还需补存旧版独立最终回复及缺许可分支的原始工具返回。

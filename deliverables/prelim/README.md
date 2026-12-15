# 车间安全资产认知智能体｜初赛复现说明

> **本目录是初赛提交包快照**（设计文档、Nexent 配置与复测材料、提交时产物）。可运行代码、
> 评测与复现命令已统一迁到仓库主树：`src/safety_agent/`、`evaluation/`、`docs/`；本包内
> `project/` 下的旧代码副本已移除，复跑请以仓库根 [README](../../README.md) 为准。

> 仓库版使用 mcp-host.invalid 替代原内网主机，导入前请按部署环境替换。演示视频和原片截图仅保留在本地提交包中，SQLite 由 restore.py 重建。

优先阅读开发设计文档。参赛信息表待队伍据实补齐。业务档案为模拟，公开原片须按来源许可另备。请在解压副本中运行，脚本可能更新同名测试记录。

## 最短验证路径

> 提交时该路径依赖随包 `project/week2` 的旧代码副本，现已移除；当前复现入口见仓库根
> README 的「快速开始 / 验证」。以下保留提交时的原始说明。

进入 project/week2，使用 Python 3.11+。以下三条命令只用标准库，无需访问模型或外部服务。

    python verify_portable.py
    python ontology.py
    python restore.py

预期依次为 PASS 11、两行 F1 统计、7 份知识文件的恢复结果。缺原片时 server_copy 为 false。portable-log.json、ontology-results.json 保存输入与输出，Nexent复测/restore.json 保留原异机记录。python portable.py 在 http://127.0.0.1:18126/mcp 提供五项只读工具。此服务不含模型、鉴权或写入发布功能，不要暴露到公网。

## Nexent 安装与配置

1. 在隔离空间创建“车间安全”知识库，上传 project/week2/fixtures 下七个 Markdown，等待索引完成。验证“作业许可有效期”和“EVT-H01”。原平台的 v1 使用 Word，附件提供文本版本。events.json 用于事件服务，不作知识切片。
2. 按需运行 python readonly_mcp.py，在受信任网络注册 workshop-history-w2，地址为服务主机的 18091/mcp。容器访问宿主机需改写地址，检查 tools/list 中的 trace_history 和 check_rule。回放依赖另行启动的 18089。
3. 历史复测使用 Nexent复测/Agent.json。导入可能自动上线，先确认空间隔离，重新选择可用推理模型和 MCP。依次询问 EVT-0_te21-001、EVT-0_te999-001 以前如何整改，核对 answer.txt 和 negative.txt。Nexent复测 下含真实截图、范围请求记录和修订提示词。
4. Agent.zip 为综合导出，综合配置下提供解包的 JSON、工具参数、提示词和两个 Skill。onsite-d6.zip 为另附现场能力。原 D2、D3、D4 服务分别依赖 18082、18083、18086，历史录制入口曾使用 28084。原服务及模型不随包完整分发，缺失时请采用轻量验证路径。不要把不同 Schema 的工具替换成同名工具。原综合配置的旧索引 ID 需重绑，搜索采用 hybrid、top_k=3、rerank=false。
5. 可选图数据库复现：在空白 Neo4j 测试库运行导入图谱.cypher，再逐段执行验证查询.cypher。图谱属于早期样例，新增历史与版本以 fixtures 及测试记录为准。

## 视频与本地会话

在 project/week2 执行 python -m pip install -r requirements.txt。依赖清单记录开发机环境，未验证所有平台均可安装。SAFE_VIDEO_ROOT 指向数据集 xjmtb22pff 的 test 文件夹，保留原目录。主流程需要 0_te21、0_te22、4_te5 等原片。用 python verify_week.py 验证四轮路由、缺证分支、版本和回放，再用 python server.py 访问 http://127.0.0.1:18089/ 。Edge 计时页用 python bench.py 后访问 18124 端口。

持续轨迹复跑需 Linux YOLO 环境、torch、ultralytics 及 YOLO11n 权重，修改 duration.py 的权重路径。随包提供已生成轨迹，仅原片哈希一致时引用。ridge.py 另需同级 train。审核.html 可在本地记录人工决定。human-review-1214.json 是原摘要唯一一次人工测试。

## 证据范围

回放演示.mp4 为原片节选与模拟记录的关联，dialog.mp4 为本地会话片段。二者没有连续展示 Nexent 全部功能。真实评测文件含内网地址，分发前确认数据集节选、截图与部署信息可授权提交。审核人与需补录的队伍信息不得虚构。

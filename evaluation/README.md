# evaluation

评测脚本、场景与报告。口径与结果说明见 [docs/evaluation.md](../docs/evaluation.md)。

```
evaluation/
├── build_manifest.py      # 18 条统一清单（main_case 6 + perception 12），逐个核对 sha256
├── manifest.csv           # 清单（由脚本生成，不手改）
├── metrics.py             # 汇总指标 -> reports/metrics.json 与 reports/METRICS.md
├── scenarios/             # 9 个验证场景（见 docs/evaluation.md）
├── assets/speech.wav      # 噪声鲁棒性用的自采中文语音
└── reports/               # 运行产物（json/csv、METRICS.md、evidence/ 精选截图）
```

重新生成报告（先 `python -m safety_agent build`）：

```powershell
python evaluation/build_manifest.py --check
python evaluation/scenarios/locate.py --require-review
python evaluation/scenarios/rule_versions.py
python evaluation/scenarios/boundary.py --degraded-only
python evaluation/scenarios/noise_robustness.py
python evaluation/scenarios/mcp_protocol.py
python evaluation/scenarios/failure_branches.py
python evaluation/scenarios/interaction.py
python evaluation/metrics.py
```

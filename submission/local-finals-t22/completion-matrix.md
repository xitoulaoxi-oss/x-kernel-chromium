# 完成矩阵

| 赛题项 | 结果 | 证据 | 状态 |
|---|---|---|---|
| 首个可运行 baseline 身份 | tag、SHA、build ID、clean rebuild、R24 别名冲突 | [baseline-provenance-final.json](./evidence/baseline-provenance-final.json) | PASS |
| 官方 before/after | 5+5 有效，三个共同端点；PSS NOT_COMPARABLE | [optimization-official-preload.json](./evidence/optimization-official-preload.json) | PASS |
| 5% 优化档 | -14.12% 页面加载；15% 档未达到 | [optimization.json](./optimization.json) | PASS（5% 档证据） |
| F2 功能链 | 当前基线 14/14 | [f2-verdict.json](./evidence/f2-verdict.json) | PASS |
| F4 稳定 | 10/10，1800 s | [stability-load.json](./evidence/stability-load.json) | PASS |
| 20 次冷启动 | 20/20 唯一 boot | [cold-start-20.json](./evidence/cold-start-20.json) | PASS |
| 崩溃诊断 | browser 142 退出，crashpad 与串口日志 | [crash-evidence.json](./diagnostics/crash/crash-evidence.json) | PASS |
| 停滞/泄漏诊断 | 2 类停滞、5 条 PSS 序列 | [stall-analysis.json](./diagnostics/stall/stall-analysis.json)、[pss-timeseries.json](./diagnostics/leak/pss-timeseries.json) | PASS |
| 干净 staging | rootfs 官方页、一键、真实截图、0.195 s 关闭 | [delivery-verify.json](./delivery-verify.json) | PASS |
| 得分纪律 | 本地 55-57/65，不含现场/答辩/名次 | [score.json](./score.json) | PASS |

总裁决：`DELIVERY_READY`。全部判定由 [final_acceptance.py](./final_acceptance.py) 从原始证据重算；不把现场表现或排名计入。

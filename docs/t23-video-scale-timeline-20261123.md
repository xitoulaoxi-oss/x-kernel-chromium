# T23 视频缩放时标修复与诊断（2026-11-23）

## 结论

session 9 的共用客机单调时间轴和单场诊断账本已从原始串口复核。48 个缩放窗记录墙钟起止和线程 CPU，每对记录线程号、配对首尾 vCPU、帧号和两个实际缓冲槽。宿主未取得调度事件，状态为 `HOST_WINDOW_UNRESOLVED`。原生 ARM64 为 `NATIVE_ARM64_NOT_RUN`，候选 NONE，`merge_allowed=false`。

## 诊断

| 项 | 结果 |
|---|---|
| 场 | session 9，PASS |
| 计划/执行 | original / original |
| 掩码 | 原 [0,1,2,3]，设置/恢复一致 |
| 账本 | 24 行，12 对 A/A、12 对 D/D |
| A/A | 中位 1.644%，P95 43.836%，超 5% 2/12 |
| D/D | 中位 1.290%，P95 3.068%，超 5% 0/12 |

12 对的最近秩 P95 等于该组最大值。最慢的 A/A 配对墙钟为 **45.144 / 28.912 ms**，客机线程 CPU 为 **36.806 / 28.948 ms**。墙钟差 **16.232 ms**，线程 CPU 差 **7.858 ms**，剩余差额 **8.374 ms** 尚待宿主事件解释。该场证据用于采集和时标诊断。 [原始串口复算](../runs/t23-video-scale-timeline-20261123/RAW-REVIEW.json)

## 离线验收

- 48 个窗口起止和持续时间一致、时间原点跨窗保持一致。vCPU 首尾在每对的两个窗口外采样。区块保存施加后与恢复后的完整掩码，施加前的每块独立快照仍缺。
- 解析器自检 5/5：good、计划/执行不一致、缺 tid、恢复掩码错误、时间原点重置均按预期接受/拒绝。
- 旧 v2 session 7/8 账本被拒绝为 MISSING_TOP_LEVEL；旧设计不能直接复用。
- 解析器允许两套反序；实跑 runner 只传了场号 9，使用内建 original 诊断计划。独立核对后，外部计划与实际账本一致。未采样的 fixed 臂记为 `NOT_RUN`，忽略空组的 `pass=true`。
- 追加负例显示空账本、错组和错误缓冲槽会被现有校验器接受，缺失 `wall_start_ms` 会抛错。归档验证器散列与预检记录不同，复核在归档版本上重跑，保留两个散列及原始结果。 [反例与版本](../runs/t23-video-scale-timeline-20261123/RAW-REVIEW.json)

## 宿主与原生

- 本机能列出 WPR CPU 配置，含 `CSwitch`、`ReadyThread`。当前会话未提升为管理员。实际权限、事件覆盖、QMP vCPU 到 Windows 线程映射和跨钟对齐仍待验证，状态为 `HOST_WINDOW_UNRESOLVED`。
- 原生 ARM64 Linux/KVM 未取得，NATIVE_ARM64_NOT_RUN。

## 停点

- 未运行 40 个五臂块、块后控制或宿主事件拆分；候选 NONE。
- 下一步离线补齐校验器与单窗身份，在不开新 VM 的条件下做宿主工具自检。原生 ARM64 到位后再单独验证性能。 [后续取证任务书](tasks/t23-video-scale-capture-readiness-20261123.md)

## 证据

- [预检](../runs/t23-video-scale-timeline-20261123/PREFLIGHT.md)
- [计划](../runs/t23-video-scale-timeline-20261123/PLAN.json)
- [报告](../runs/t23-video-scale-timeline-20261123/REPORT.md)
- [账本校验器](../runs/t23-video-scale-timeline-20261123/verify_ledger.py)
- [SUMMARY.json](../runs/t23-video-scale-timeline-20261123/SUMMARY.json)
- [独立复算](../runs/t23-video-scale-timeline-20261123/INDEPENDENT-ACCEPTANCE.json)
- 原始批次：expriment-perf/runs/t23-video-scale-timeline-20261123T142746Z/

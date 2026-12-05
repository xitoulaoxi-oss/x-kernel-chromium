# T23 视频缩放采集就绪（2026-11-23）

## 结论

新校验器以 session 9 原件和外部计划为正例：24 行、12 对 A/A、12 对 D/D 全部通过；固定臂零样本标记 NOT_RUN。9 个离线负例全部按结构化错误拒绝，旧格式返回 LEGACY_FORMAT_LIMITED。宿主 WPR 采集被权限阻断，未启动新 QEMU；原生 ARM64 未取得。候选 NONE，merge_allowed=false。

## 账本验收

- session 9：plan=original、executed=original；原掩码 [0,1,2,3] 设置/恢复一致。
- 24 行；A/A 12 对、D/D 12 对；固定臂 0 对，标记 NOT_RUN。
- 每窗 wall_start + wall_ms = wall_end；同一时钟原点；缓冲槽、线程号、窗首尾 vCPU、帧号齐全。
- 计划与执行逐块比对，配额、对归属和 A→D 执行顺序均通过。

## 负例

| 负例 | 结构化结果 |
|---|---|
| 空账本 | EMPTY_LEDGER |
| 缺一对 | MISSING_PAIR:0 + QUOTA:D_orig |
| 错组 | MISSING_PAIR:0 + QUOTA:A_orig |
| 错误槽号 | BUFFER_SLOT |
| 缺起止时标 | MISSING_TIME:wall_start_ms |
| 掩码错误 | AFTER_MASK_RESTORE |
| 时间原点重置 | WINDOW_DURATION |
| 两场相同顺序 | DUPLICATE_ORDER |
| 旧格式 | LEGACY_FORMAT_LIMITED |

9/9 负例通过；正例无错误。

## 宿主 WPR

- WPR 10.0.26100；初始 WPR is not recording。
- 尝试 wpr -start CPU -filemode：错误码 0xc5585011，Failed to enable the policy to profile system performance.
- 当前会话非管理员；未取得 CSwitch/ReadyThread 事件，也未启动 trace。
- 结论：HOST_TOOL_BLOCKED / HOST_WINDOW_UNRESOLVED；未启动新 T23 诊断。

## 原生

原生 ARM64 Linux/KVM 未取得：NATIVE_ARM64_NOT_RUN；Windows TCG 不代替原生结论。

## 停点

- 未运行五臂块、宿主事件拆分或真实 Chromium 接入；候选 NONE。
- 下一步需要管理员权限的宿主调度采集或原生 ARM64。

## 证据

- [预检](../runs/t23-video-scale-capture-readiness-20261123/PREFLIGHT.md)
- [计划](../runs/t23-video-scale-capture-readiness-20261123/PLAN.json)
- [校验器](../runs/t23-video-scale-capture-readiness-20261123/verify_readiness.py)
- [复算输出](../runs/t23-video-scale-capture-readiness-20261123/READINESS-REVIEW.json)
- [宿主 WPR](../runs/t23-video-scale-capture-readiness-20261123/HOST-WPR.json)
- [报告](../runs/t23-video-scale-capture-readiness-20261123/REPORT.md)
- [SUMMARY.json](../runs/t23-video-scale-capture-readiness-20261123/SUMMARY.json)
- [独立复算](../runs/t23-video-scale-capture-readiness-20261123/INDEPENDENT-ACCEPTANCE.json)

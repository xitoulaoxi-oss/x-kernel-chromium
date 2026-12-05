# T23 观察链可复核与转储独立验收（2026-11-24）

批次 `t23-chromium-observer-and-dump-20261124T124143Z`。**P0 观察链与受控退出正例通过。五个自然窗未记录故障上下文。项目读取器可读受控 MDMP 原型，标准布局验收未通过，原生 Crashpad 仍阻断。** [任务书](tasks/t23-chromium-observer-and-dump-20261124.md) · [上轮验收](t23-natural-fault-and-dump-20261124.md)

| 项 | 独立裁决 | 复核结果 |
|---|---|---|
| P0 身份与观察器门 | `P0_CHAIN_PASS` | 往返前后客机身份独立复采一致、mono 前进；链协议自检 16/16 + 真实原件重放 22/22 负例全拒；单场 12/12 |
| 观察器退出识别 | `OBSERVER_EXIT_DETECTION_PASS` | 单次未见记 MISS、独立确认才记 EXIT_CONFIRMED、PID 复用单列；可控 `sleep 2` 子进程 `wait_rc=0` 验证真实退出被识别 |
| 自然故障栈 | `NO_NATURAL_FAULT_OBSERVED` | 5 个预登记窗首尾合计 **1,798 s**、零 `XK_FAULT_CONTEXT`。焦点证据通过，输入与循环窗的功能证据为部分覆盖。 |
| 标准 minidump | 格式验收未过 | 670 B MDMP 原型可由项目读取器读回，本地字段对账保留。按 Breakpad 规范解读流目录时，多个流指向头部或目录本身。 |
| Crashpad 原生 | `MINIDUMP_BLOCKED` | 本轮无原生产物；`ptrace` 阻断沿用上轮受控场实测；标准 MDMP 不作替代声明 |

复算各场检查：冒烟与 5 个自然窗各 **12/12**。8 项冻结资产全量匹配；T23 包 `check_assets` PASS；链接 330 条 0 缺失 0 越界；QEMU 终态 0；`merge_allowed=false`、零上传，正式包与默认入口未改。

独立从原件复算冒烟及五个自然窗的 12 个通用检查，均通过。8 场 QMP 均正常退出。预登记负载另行裁决。窗 02 的原始焦点记录显示两个窗口 ID 和 **9 次焦点变化**。窗 03 保存 17 组 QMP 输入，DOM 前后值一致，页面变化与回显仍待验证。窗 04 的 **8 次**记录依赖非空窗口标题计数，缺少逐次新导航的开始和完成证据。因此记录 **5 个观察窗、3 个满足本轮负载证据的窗**，其中 3 窗的首尾跨度合计 **1,138 s**。两个诊断尝试按原件保留。

**标准布局复核。** Breakpad 的流目录每项依次是流类型、数据长度和文件偏移。该原型写成流类型、偏移和长度，本地读取器与第二路结构审计采用同一反向顺序。例如 SystemInfo 原始条目为 `(7, 92, 32)`，按规范定位到文件偏移 32，恰为流目录的开头。项目读取器从原型中读出的 PC `0x1a42c8c` 仍与受控原件一致。 [Breakpad 格式定义](https://raw.githubusercontent.com/google/breakpad/main/src/google_breakpad/common/minidump_format.h)

**整体未完成。** 自然故障调用栈未取得，标准 minidump 待修复并用独立标准工具读回，原生 Crashpad 沿用受控场实测的 `MINIDUMP_BLOCKED`。

实验原件（本地实验区）：`D:/x-kernel-dsh-bridge/submission/expriment-perf/runs/t23-chromium-observer-and-dump-20261124T124143Z/`（含 `PLAN.json`、`PREFLIGHT.json`、`STATUS.json`、`INDEPENDENT-REVIEW.json`、`CHAIN-NEGATIVE-REPLAY.json`、`CHAIN-SELFTEST.json`、`P2-PREREGISTRATION.json`、`P3-DUMP-REVIEW.md`、`minidump/`、`REPORT.md` 与各场原件）。

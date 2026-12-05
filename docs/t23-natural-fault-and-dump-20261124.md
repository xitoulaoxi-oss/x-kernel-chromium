# T23 自然故障观察与标准转储独立验收（2026-11-24）

批次 `20261124T104402Z`。**P0 硬门通过、观察器冒烟通过、标准读取通过；自然窗未取得自然故障；原生 minidump 仍阻断，整体未完成。** 独立复算从原始串口与落盘原件重推，不采信 runner 自评。 [任务书](tasks/t23-chromium-natural-fault-and-dump-20261124.md)

| 项 | 独立裁决 | 复核结果 |
|---|---|---|
| P0 硬门 | `P0_READONLY_EVIDENCE_PASS` | 正确原件通过，**15 类负例 15/15 结构化拒绝**（含整组时标缺失、仅 nonce 的就绪残行、超时后宿主请求、往返身份变化），伪造就绪行拒绝；就绪/完成行按阶段分别校验宿主单调截止 |
| 观察器冒烟 | `SMOKE_PASS` | 观察器在 driver 之前启动，59 次心跳、48 次 APPEAR、39 次 EXIT、`CLOSE_NORMAL`，覆盖 253 s；同进程映射 SHA `203b4e91…` 与串口原件一致；P0、截图、PSS/R55、QMP 均复核 |
| P2 自然 | `NO_NATURAL_FAULT_OBSERVED` | 4 个预登记窗（official / windows / input / loop）观察器首尾累计 **1,368 s**，44 个负载记录，零 `XK_FAULT_CONTEXT`。其中有同场映射文件的三个窗合计 **1,006 s**，窗 02 缺映射文件。 |
| P3 XKDIAG1 | 文档更正 | 头实际 **28 B**（`<8sIIIII`），上一批次报告误写 24 B 已更正；受控读回原件仍有效 |
| P3 标准读取 | `STANDARD_READER_READBACK_PASS` | 从受控现场生成 804 B ELF64 AArch64 core，`readelf -h/-l/-n` 7/7 读回，独立读取器读出 PC `0x1a42c8c` / signal 5 / 线程 152 与同场一致，12 类负例全拒 |
| P3 原生 | `MINIDUMP_BLOCKED` | 内核串口实测 `ptrace` 未实现，`*.dmp` 计数 0；ELF core 与 XKDIAG1 均非原生 minidump，不作替代声明 |

复算各场检查：smoke **15/15**，自然窗 01/03/04 各 **15/15**，窗 02 **14/15**（同进程 premap 采集缺口，P0 与观察器均通过，记为覆盖缺口不伪造）。8 项冻结资产全量匹配；T23 包 `check_assets` PASS；链接 328 条、0 缺失 0 越界；QEMU 终态 0；`merge_allowed=false`、零上传，正式包与默认入口未改。

共 15 场 QEMU（5 场采用、10 场诊断尝试保留原件）。诊断尝试覆盖：观察器串口交错、PID 查找失败、提示符竞态、relay `pkill` 自杀、relay 命令丢失、脚本未取回、前台任务竞态、观察器收尾判定、`case` 内 `continue` 跳出循环等，每轮只修一个可检验问题。

## 原件复核补充

- **P0 正例与硬门。** 五场的原始请求回执与分阶段到达记录可复算。在线往返后只保存 `/json/version`，其中可再次核验 UUID 与 Browser。该原件没有 PID 与启动时标，仍需往返后独立采集这两个字段。
- **观察范围。** 观察器在浏览器驱动前启动，五场均正常收尾。原始串口出现相同 PID 与启动时标的 `EXIT` 后再次 `APPEAR`，这些事件只能表示一次扫描未见该进程。同场 `MODULE_MAP` 行的 SHA 字段缺 JSON 引号，观察器解析将其跳过。窗 02 有同身份的原始摘要，缺对应的映射字节文件。窗口负载的 12 个 tick 均显示两个窗口，活动窗口 ID 在采样点相同，因此这批只能确认双窗口存在，切换结果待单独核对。
- **ELF 读回范围。** 两种读取器读回受控场的信号、故障线程、PC/SP/FP/LR 和模块映射，12 类负例重放全拒。生成器以零填充未采集的 X0–X28、PSTATE，进程描述也有格式占位字段。文件只含 note 段，栈内存和其他线程未采集。原生 minidump 阻断的实测原件来自上一批受控转储场 `20261124T090550Z/p3-controlled`。

**整体未完成。** 自然故障栈尚未取得。受控 ELF note 读回通过，标准 minidump 读回和原生 Crashpad 文件仍待证。

实验原件：`D:/x-kernel-dsh-bridge/submission/expriment-perf/runs/t23-chromium-natural-fault-and-dump-20261124T104402Z/`（含 `PLAN.json`、`PREFLIGHT.json`、`STATUS.json`、`INDEPENDENT-REVIEW.json`、各窗账本与串口原件、`standard-dump/`、`GATE-NEGATIVE-REPLAY.json`、`P2-PREREGISTRATION.json`、`REPORT.md`）。

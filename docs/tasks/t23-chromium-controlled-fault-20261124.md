# T23 Chromium 受控崩溃与符号栈续接任务书

本轮优先验证 **Chromium 本体的一次受控崩溃能否留下同场可复算的符号栈**。上一批已经用独立探针验证内核页故障采集，能还原四帧。后续六场 Chromium 均正常，等待自然崩溃没有给出新的故障现场。此次用项目已经使用过的 Chromium 自带诊断入口验证采集链，再把成熟采集器带入后续计划内的自然观察。 [上轮取证验收](../t23-chromium-fault-stack-20261124.md) · [既有 Chromium 诊断记录](../20261111/diagnostics-guide.md)

## 1. 冻结与复用

| 用途 | 路径与身份 |
|---|---|
| T23 实验母本 | `D:\x-kernel-dsh-bridge\submission\release-20261123\recipient-r2\unpacked\complete\local-finals-t23`，manifest `ff224150e2a490b4f9531e77174bb822514ebb0c8ad6ef42861b072b37925448` |
| 正式 T23 | `D:\x-kernel-dsh-bridge\submission\for github\submission\local-finals-t23`，manifest `2e0ec38fd2cc251e3a60f6182a62d454ecf7a751db80abf424acc32527456cff` |
| 已验证诊断原件 | `D:\x-kernel-dsh-bridge\submission\expriment-perf\runs\t23-chromium-fault-stack-20261124T034053Z`，诊断内核 SHA-256 `dd95f5f6a6d53a01d1a4bc24276064fa1e6c1a1da5a227b13092a73300a952cc` |
| 新批次输出 | `D:\x-kernel-dsh-bridge\submission\expriment-perf\runs\t23-chromium-controlled-fault-<UTC批次ID>` |

开工前核对两份母本的 manifest、内核、盘和指定页。复用上一批轻量映射采集、Build ID 匹配与地址换算工具。沿用 standard、单 QEMU 串行和快照盘。诊断文件及内核只落隔离目录，`merge_allowed=false`。 [符号身份与地址换算](../../runs/t23-submission-20261125/P1-crash-symbolization.md) · [上轮独立复算](../../runs/t23-chromium-fault-stack-20261124/INDEPENDENT-REVIEW.json)

## 2. P0 固定一场对照、两场 Chromium 受控自测

1. **一场正常对照。** 用上轮诊断内核跑指定页、renderer、PSS/R55 和 QMP 退出验收。保存浏览器 PID、进程启动时标、CDP 浏览器端点身份和模块映射的散列。复核启动至验收期间无故障标记。
2. **两场 Chromium 受控自测。** 只作用于本批专用快照内的 Chromium，使用既有诊断记录中的内置 `Browser.crash`。先保存指定页及启动验收，再保存故障触发前最近的映射、进程身份和外部发起时标。预登记受控退出的预期结果、观察超时和 QMP 收尾。两场各保存原始串口、故障线程记录、是否确实触发退出和最终 QMP 状态。启动通过与受控退出分列。
3. **先确认实际故障分支。** 上轮隔离内核已验证的是未解决的用户态页故障分支。若内置诊断触发另一种异常或终止信号，依据同场原件识别路径。只为已确认分支增加同一套有界采集，沿用进程过滤、帧数上限和原有信号处理。新诊断构建单独登记，再完成一场正常对照与两场受控自测。若分支仍无法识别，交付触发与退出记录，状态记 `CONTROLLED_CHROMIUM_CONTEXT_UNAVAILABLE`。

### P0 判定

- 同一 Chromium 身份用 **本场编号、PID 和启动时标**对账。故障线程用 TID 和线程上下文确认。故障记录与触发时标、退出和 QMP 收尾均须能追溯原件。
- 用对应模块的 Build ID、映射范围及文件偏移复算 PC 函数。再用现场栈帧数据按顺序展开，报告每帧的函数、地址、所属模块和停止原因。有模块身份缺失或帧链中断时，保留已确认帧和原因。
- 两场都能解析故障 PC 时记 `CONTROLLED_CHROMIUM_PC_SYMBOLIZED`。两场都能进一步复算调用者时记 `CONTROLLED_CHROMIUM_STACK_PARTIAL`，并报告实际帧数。具备完整的原始数据与复算覆盖才做完整栈判定。
- 受控 Chromium 证据与自然故障分开。上轮独立探针的四帧作为采集链回归证据。历史故障的条件符号保留原有口径。

## 3. P1 将采集接到已有计划的自然观察

P0 通过后，在下一份已登记的启动或长稳诊断批次中启用故障采集。先公布固定窗口、运行模式、诊断构建身份和失败分母。启用诊断采集的场次单独归档。当前六场无自然故障的裁决保留；没有新的取证能力或观测场景时，继续复用原件。

- 命中自然故障后，优先核对故障与映射是否同场、同进程、同启动身份。拿到 PC 后先做单帧符号化，再复算并标注可确认的调用帧。若只有地址、缺映射或缺栈，各自给出状态。
- 映射初期继续覆盖浏览器主进程。若实际故障落在 renderer 或其他角色，先验明其 PID 及角色来源，再增加有界采集。两份对象的映射分别保存。
- 未观察到真实故障时保留固定分母与 `NO_NATURAL_FAULT_OBSERVED`。报告明确写出受控 Chromium 取证能力所覆盖的范围。

## 4. P2 minidump 独立验收

发布内核实测 `ptrace` 返回 `ENOSYS`，当前交付记录保持 `MINIDUMP_BLOCKED`。如有独立可用的读取或采集通道，先受控验证实际产出的 minidump 文件能被独立工具读回，并核对异常、故障线程、模块身份、符号和原始哈希。仅有寄存器或帧片段时，按原始证据名称归档。任何正式内核接口补齐另立任务。

## 5. 交付

保留 `PREFLIGHT.json`、诊断脚本和散列、逐场账本、受控触发或自然故障身份、原始串口、映射、故障线程上下文、独立复算、QMP 退出、冻结资产复核与 `REPORT.md`。同步 OVERVIEW 时分别列出独立探针、受控 Chromium、自然 Chromium 和 minidump 四项状态。

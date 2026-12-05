# T23 CDP 中继与 Chromium 受控崩溃续验任务书

上一轮 v6、v7 共四次受控尝试都停在 CDP HTTP 发现阶段，`Browser.crash` 发送数为 **0/4**。runner 等待就绪时未刷新串口，截止后仍尝试发现端点。本轮先用 **一场只读冒烟**验明通道。通过后另开 **两场受控自测**，确认能取得同场线程上下文和可复算的符号栈。 [上轮验收](../t23-chromium-controlled-fault-20261124.md)

## 1. 冻结母本与复用入口

| 用途 | 路径或身份 |
|---|---|
| 冻结实验母本 | `D:\x-kernel-dsh-bridge\submission\release-20261123\recipient-r2\unpacked\complete\local-finals-t23`，manifest `ff224150e2a490b4f9531e77174bb822514ebb0c8ad6ef42861b072b37925448` |
| 正式 T23 | `D:\x-kernel-dsh-bridge\submission\for github\submission\local-finals-t23`，manifest `2e0ec38fd2cc251e3a60f6182a62d454ecf7a751db80abf424acc32527456cff` |
| 本轮诊断内核、映射采集 | `expriment-perf/runs/t23-chromium-controlled-fault-v6-20261124T053201Z/`，`diagnostic.bin` SHA-256 `348ea2c711938f016683f7caf4dc77f0dbe8280264102fcdfcfba81aa1116350` |
| 已跑通的客机中继 | `expriment-perf/runs/t23-mem-input-ready-regression-20261124T022139Z/tool-recovery/`，复用 `bootstrap.sh` 的中继段和 `collect.py` 的宿主转发设置 |
| 新批输出 | `D:\x-kernel-dsh-bridge\submission\expriment-perf\runs\t23-cdp-relay-controlled-fault-<UTC批次ID>` |

相对路径以 `D:\x-kernel-dsh-bridge\submission` 为根。开工检查两份清单、发布内核、盘、指定页，以及诊断内核、脚本和匹配符号的身份。固定 Windows QEMU TCG、standard、快照盘和单 QEMU 串行。中继只转发给本场本机工具，宿主监听绑定回环地址。关闭 Chromium 和 QEMU 重追踪。正式包、默认模式和既有批次保留原样，`merge_allowed=false`。 [符号身份及地址转换](../../runs/t23-submission-20261125/P1-crash-symbolization.md)

## 2. P0 修复就绪判定，在一场中只读验通

1. 保留已通过指定页验收的 Chromium。沿用同一 PID、启动时标和浏览器端点。将短命令与脚本分离，复用已跑通的客机 CDP 中继。固定等待期间持续读取串口，匹配当前场 nonce 的**完整就绪行**。超时即记录原因并结束这一段。离线校验分块、旧场标记、超时、错误浏览器身份四个反例。
2. 先验明客机本地 Chromium 端点，再验中继，最后验宿主。分别保存客机从 Chromium 回环端点读取的 `/json/version`、客机中继端口的同一查询、宿主经转发取得的同一查询。比较浏览器 WebSocket 路径中的 UUID，并在前后两端核对 PID、启动时标及本场 nonce。分别记录 HTTP 状态、错误和超时层级。
3. 宿主连接同一个浏览器级 WebSocket，以唯一请求 ID 调用只读 `Browser.getVersion`，验收匹配回执且身份未变。同步保存指定页、renderer、截图、PSS/R55、浏览器映射和 QMP 退出。**以上各项通过才记 `CDP_RELAY_VALIDATED`。** 客机直连失败先查调试端点是否就绪，客机直连通过后才查中继和宿主转发。P0 未通过时停在对应层级，保留原件。

## 3. P1 两场独立受控崩溃，验收同场证据

P0 通过后另开固定 **两场**。每场先完成原启动验收，再复核 P0 的只读往返，以及故障前最近的映射和身份。在刚通过只读校验的同一 WebSocket 上执行 Chromium 内置 `Browser.crash` 自测。两场保持独立并保留完整分母。

- **触发与退出分开记。** 保存本场 nonce、浏览器 PID/启动时标、UUID、请求 ID、实际发送时标，以及是否得到回执、同一进程是否退出和 QMP 收尾。连接关闭本身只记录为传输事件。受控退出若先于 CDP 回执，用进程退出记录和同场异常记录对账。
- **先验故障，再解析。** 从原串口核对实际故障类型、PID/TID、故障时标、PC、寄存器和栈帧。用同场模块映射及匹配 Build ID 独立复算。每帧记录函数与模块，首次缺映射、错身份或栈链无效时停止，并写明已确认的帧数。
- **按实际证据裁决。** 发送未完成记 `TRIGGER_NOT_SENT`。已发出且有退出证据、上下文仍缺时记 `CONTROLLED_CHROMIUM_CONTEXT_UNAVAILABLE`。两场均能解析 PC 时记 `CONTROLLED_CHROMIUM_PC_SYMBOLIZED`，两场均有可复算调用者时另记 `CONTROLLED_CHROMIUM_STACK_PARTIAL` 和实际帧数。若记录显示故障进入当前内核尚未覆盖的路径，另批登记该分支及限定改动。

## 4. 交付与停点

输出 `PREFLIGHT.json`、串口就绪原件、三段 HTTP 结果、WebSocket 请求与回执、原始故障现场、逐场账本、独立复算、QMP 退出、冻结资产复核和 `REPORT.md`。同步 OVERVIEW 中的只读通道、受控 Chromium、自然故障和 minidump 四项状态。

自然崩溃继续接入后续已计划的诊断批次，既有六场无自然故障的结论留档。minidump 保持 `MINIDUMP_BLOCKED`，取得实际文件并独立读回后才更新。 [上轮自然观察与转储证据](../t23-chromium-fault-stack-20261124.md)

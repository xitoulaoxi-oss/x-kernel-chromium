# T23 Chromium 崩溃取证批次验收

2026-11-24。批次 `20261124T090550Z` 的只读正例和受控固定组通过原件复核。自然故障观察与标准格式转储继续推进，整体为 `overall_complete=false`。 [前序任务书](tasks/t23-chromium-crash-evidence-closure-20261124.md)

| 项 | 独立裁决 | 复核结果 |
|---|---|---|
| P0 | `P0_READONLY_EVIDENCE_PASS` | 三跳 UUID 一致，宿主 `Browser.getVersion` 请求与回执 ID 1038829 对上，映射与串口解码字节一致，截图 91,987 B 可读取。就绪、完成、宿主请求时标依次早于会话截止。原 9 类负例重放全拒。 |
| P1 | `P1_CONTROLLED_EVIDENCE_PASS` | 两场各从 SIGTRAP 的 PC 与 8 条原始调用者记录复算出 9 个栈位置。触发、串口退出、同场映射按 PID、启动时标与 nonce 对账。两场止于 `frame_limit`。 |
| P2 | `NO_NATURAL_FAULT_OBSERVED` | 该窗验通只读链并留有串口、页面、截图、内存和映射。串口零故障上下文。生命周期观察器未启用，进程级观察覆盖未验证。 |
| P3 | `P3_ALTERNATIVE_DUMP_READABLE`，原生 `MINIDUMP_BLOCKED` | 5,370 B 的项目自有 `XKDIAG1` 文件可读，异常、线程、寄存器、模块与同场串口及帧记录一致，10 类原负例重放全拒。本场串口记录 `ptrace` 未实现，`*.dmp` 计数为 0。 |

本次核验 8 项冻结资产，复算 5 场采用试次的暂存清单，每场 15 项哈希一致。9 场均保存 QMP 正常退出和返回码 0，含 4 场诊断尝试。固定受控组的浏览器启动时标分别为 2451、2294，故障 PC 均为 `0x1a42c8c`，调试 Build ID 为 `d5707342d524a86eb6c554063d6e045bc5e0b0ec`。时序判断只采用同源宿主单调时钟，客机退出记录用于进程身份与事件对账。

P0 的实际正例有完整行和到达时标。追加两个离线反例，发现调用方完全省略时标参数、就绪行仅保留本场 nonce 时，解析器仍放行。runner 的阶段超时分支只写标记，仍会发宿主查询。下轮将超时结束、字段完整性和身份复验一并做成硬门。

P2 的 `browser-lifecycle.json` 事件为空，当前 runner 只在 P1/P3 启动观察器。该窗保留在历史分母，结论限定为该串口观察窗未见自然故障。下轮需从启动前追踪 browser、renderer 等进程身份，记录实际覆盖时段和观察终点。

转储文件头按实际结构为 28 B，之后为 JSON 和 32 B 的载荷摘要。该文件来自受控场的项目自有格式，读回验收已通过。标准 minidump 读回与自然故障场适用性继续单列。

本机原始批次 `D:/x-kernel-dsh-bridge/submission/expriment-perf/runs/t23-chromium-crash-evidence-closure-20261124T090550Z/`。保留各场 `console.log`、`stage/serve-manifest.json`、`serial-arrivals.json`、WS 原件、退出与映射文件，以及 `p3-controlled/chromium-fault.xkdiag1`。 [下一轮任务书](tasks/t23-chromium-natural-fault-and-dump-20261124.md)

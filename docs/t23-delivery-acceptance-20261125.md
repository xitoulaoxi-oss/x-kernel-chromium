# T23 交付验收摘要（2026-11-25）

本摘要供发布树内引用；实验室绝对路径只列在路径表中，不作为分发包链接。

## 发布包与冻结身份

| 对象 | 身份 |
|---|---|
| 正式 T23 manifest | 2e0ec38fd2cc251e3a60f6182a62d454ecf7a751db80abf424acc32527456cff |
| 冻结实验母本 manifest | ff224150e2a490b4f9531e77174bb822514ebb0c8ad6ef42861b072b37925448 |
| 发布内核 | e9f55c765022fc4f0095e2c5b08da760600dfe7787bccc60ac561f4bf6003e9b |
| 磁盘 | 6db09c980c34158b236a1b63979e911207a1e59b3b76125439d4b8e831d6db8a |
| 指定页 | 831cf28f3748940b450d1da325aa39a2dcaea2fee15b0532bf4111144d176b38 |

## 可复算结果

| 项 | 结果 | 边界 |
|---|---|---|
| 受控泄漏 | buggy 1.475→6.476 MB（每轮约 +1 MB）；clean 恒定 0.475 MB；独立复跑一致；盲化 A/B 判 A 保留 | 未取得 renderer PID/启动时标对账；快照路径只到 Builtins→(object elements)，sessions/闭包链由源码补充 |
| 受控 Chromium 栈 | 两场各 9 个栈位置 | 原始证据见同场受控故障原件；不折算自然故障 |
| 输入与循环 | 60 s 输入窗点击命中 INPUT、唯一文本回显；180 s 循环窗 21 次实际导航、21 个不同 loaderId、同一 frameId、全部 loadEventFired；V8 堆 9.537 MB 持平 | 未做匿名/文件映射构成；60 s 输入仍按短窗统计 |
| 自然故障 | NO_NATURAL_FAULT_OBSERVED | 60 s 输入窗与 180 s 循环窗，0 个故障上下文；导航 loaderId 已闭合 |
| 标准 minidump | 新 1430 B：异常流 168 B、完整 912 B context、108 B 模块、56 B SystemInfo，21/21 对账、6/6 负例 | STANDARD_MINIDUMP_PASS；786 B 旧件保留为 MINIDUMP_PARTIAL_READBACK |
| 原生 Crashpad | MINIDUMP_BLOCKED | ptrace ENOSYS 旧证据 |

## 文件散列

- 786 B 旧派生转储：1eada218b75e03e745ca834e6b3a4f17416dce9f12772c233066a3f4fde2246c
- 1430 B 新派生转储：cf88276f894a74175efc0a0a786a81f46a023ea0c4d30779d2e2e66a95e2d594
- 930 B 旧原型：保留在同场原件目录，按文件原件复核。
- Breakpad 头文件：minidump_cpu_arm64.h db180a1f...；minidump_format.h 6e88e2f0...

## 原件索引

| 用途 | 绝对路径（实验室） |
|---|---|
| 上轮批次与 786 B | D:/x-kernel-dsh-bridge/submission/expriment-perf/runs/t23-leak-location-and-crash-evidence-20261124T144859Z/ |
| 同场受控故障 | D:/x-kernel-dsh-bridge/submission/expriment-perf/runs/t23-chromium-crash-evidence-closure-20261124T090550Z/p3-controlled/ |
| 本批 | D:/x-kernel-dsh-bridge/submission/expriment-perf/runs/t23-delivery-and-diagnostics-revalidation-20261125T002400Z/ |

## 未闭合项

- 786 B 旧件仍是 MINIDUMP_PARTIAL_READBACK；1430 B 新件为标准格式通过。
- 受控泄漏补到浏览器级进程列表与客机 /proc PID/starttime（149 浏览器、324/349 renderer、1794 新 renderer），target→renderer 仍为推断；快照路径未闭合到具体监听器闭包。
- 正常负载有 60 s 输入与 180 s 循环窗；未做匿名/文件映射构成。
- 自然故障栈未取得；原生 Crashpad 仍阻断。

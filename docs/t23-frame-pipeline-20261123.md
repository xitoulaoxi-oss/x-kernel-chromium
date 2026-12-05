# T23 视频与输入延迟分段（2026-11-23）

## 结论

包验收 **5/5**，独立复算 **12/12**。确认四场启动和 RFB 观察有效，P1 的阶段归因仍未闭合。宿主场实际请求 GTK，`measure.py --frame-timeline` 报 `Expected one visible QEMU window, found 0`。这条记录确认枚举和过滤后的匹配数为零，失败原因待核实。RFB 结果及失败原件保留，阶段裁决维持 `INCONCLUSIVE_HOST_ENDPOINT_MISSING`，`merge_allowed=false`。 [独立复算](../runs/t23-frame-pipeline-20261123/INDEPENDENT-ACCEPTANCE.json)

## P0

- 包：release-20261123/recipient-r2/unpacked/complete/local-finals-t23，manifest ff224150…；内核 e9f55c76…；盘 6db09c98…；页面 831cf28f…。
- RFB 冒烟 p0-smoke 通过。首帧 71.808 s、页面 23,060.4 ms、renderer 151.53 s、PSS 394,327 kB。打字与滚动各 8/8 可见。Chromium 报告视频总帧 332、掉帧 200、回调 51。
- 宿主桌面 p0-frame：失败，保留 report.json 和串口原件。 [P0 报告](../runs/t23-frame-pipeline-20261123/P0.md)

## P1 固定四场

顺序为轻采集 → 诊断 → 诊断 → 轻采集，四场均通过启动与 RFB 采集检查，单 QEMU 串行。每场指定页检查后做 32 次打字、32 次滚轮、12 秒视频。两场诊断的 trace 为 QEMU VirtIO GPU 命令。

| 场 | QEMU trace | 首帧 s | 页面 ms | 打字可见 | 打字 RFB P50/P95 上界 ms | 滚动可见 | 视频掉帧 |
|---|---|---:|---:|---:|---|---:|---:|
| p1-light-1 | off | 73.371 | 22,792.1 | 32/32 | 184.838 / 187.395 | 20/32 | 77.508% |
| p1-diag-1 | on | 74.291 | 22,575.8 | 32/32 | 189.475 / 271.010 | 20/32 | 69.040% |
| p1-diag-2 | on | 71.339 | 22,519.6 | 32/32 | 188.879 / 192.626 | 20/32 | 74.204% |
| p1-light-2 | off | 73.719 | 22,343.0 | 32/32 | 191.622 / 269.781 | 20/32 | 77.982% |

- 打字全部在期限内可见。每场滚动第 1–20 次有 DOM 位移与 RFB 标记，第 21–32 次无回显。四场最后一次位移均到 **2281 px**。每场串口有 **32 条**不同时间戳的 `REL_WHEEL=-1`，旧解析用无符号正则而漏计。旧场未记 DOM 上限，探针滚动空间耗尽仍需用对照确认。滚动 P95 上界保持未定。
- evdev 点估计取了串口响应结束一侧的时标，且是观察线程读到事件的时间。原件复算的收尾锚点宽 **455–469 ms**。浏览器与 evdev 的点估计缺少排序依据，两个中位数保留在历史分析中。
- 诊断启动的三类显示命令各 679/680 次，打字各 34 次，滚动各 129–132 次，视频各 46 次。视频掉帧 69.04–77.98%，回调 50–55，RFB 像素变化 19–26。Chromium 线程事件和宿主桌面帧号待采。
- 诊断减相邻轻采集，打字 P95 上界相差 **+83.615 / −77.155 ms**，视频掉帧率相差 **−8.468 / −3.778 个百分点**。本批没有 A/A 噪声验证，原“差异均在噪声带”不作验收结论。

## 证据

- [P1 原执行报告](../runs/t23-frame-pipeline-20261123/P1.md)
- [P1-SUMMARY.json](../runs/t23-frame-pipeline-20261123/P1-SUMMARY.json)
- [P1-LAYERS.json](../runs/t23-frame-pipeline-20261123/P1-LAYERS.json)
- 原始批次：expriment-perf/runs/t23-frame-pipeline-20261123/20261123T042126Z/（p0-smoke、p0-frame、p1-light-1、p1-diag-1、p1-diag-2、p1-light-2）。

## 未完成

- 宿主桌面窗口、桌面帧号、物理屏幕时标。
- 视频解码、软件合成、换缓冲的同帧事件和线程级等待。
- P2 候选尚未准入。 [续作任务书](tasks/t23-frame-pipeline-recovery-20261123.md)

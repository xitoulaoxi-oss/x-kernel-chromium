# T23 视频缩放长尾定位（2026-11-23）

## 结论

两次独立冷启动均 PASS，四块、96 对账本和像素校验完整。原掩码与固定 CPU 两臂在两场都没有同时通过 A/A 与 D/D 的 3%/5% 门，裁决 **INCONCLUSIVE_TAIL_CALIBRATION**，未进入五臂块，候选 **NONE**，merge_allowed=false。

| 场 | 臂 | A/A 中位 | A/A P95 | A/A 超 5% | D/D 中位 | D/D P95 | D/D 超 5% | 过门 |
|---|---|---:|---:|---:|---:|---:|---:|---|
| 5 | 原掩码 | 0.877% | 8.166% | 4/24 | 0.316% | 3.641% | 0/24 | 否 |
| 5 | 固定 CPU0 | 2.946% | 8.233% | 5/24 | 1.929% | 6.254% | 3/24 | 否 |
| 6 | 原掩码 | 0.557% | 6.853% | 2/24 | 0.606% | 4.821% | 1/24 | 否 |
| 6 | 固定 CPU0 | 1.317% | 5.412% | 2/24 | 1.844% | 6.694% | 5/24 | 否 |

原掩码的 D/D 两场均过 5% 门，设置固定 CPU0 的区块两场 D/D 均越线。两场 A/A 也都越线。超过 5% 的 **22/22 对**中，客机线程 CPU 与墙钟差同向。 [原始串口复算](../runs/t23-video-scale-tail-calibration-20261123/RAW-REVIEW.json)

## 亲和与顺序

- 原始掩码为 `[0,1,2,3]`，固定掩码设为 `[0]`。源码在每块开始和结束调用 `sched_setaffinity` 和 `sched_getaffinity`，并检查返回值。账本只保留读回掩码的首个元素，两种掩码的首项都为 0，无法复核完整读回值。
- 场 5：原 → 固定 → 固定 → 原；场 6：固定 → 原 → 原 → 固定。
- 每场 4 块 × 24 对 = 96 对；A/A、D/D 各 48 对；每臂 2 块，各 24 对 A/A 与 24 对 D/D。

## 宿主与时钟

- 客机线程时钟可用，分辨率 1 µs；两次读取中位约 0.0167–0.0170 ms。
- 宿主 vCPU 到 Windows QEMU 线程的映射和调度事件未建立，HOST_WINDOW_UNRESOLVED；本批不使用宿主等待或 QEMU 进程用量做缩放窗口归因。
- 物理屏幕时标留空。

## 限制

- `before_cpu` 和 `after_cpu` 是掩码首项。逐窗线程号、窗首尾 vCPU 和实际缓冲槽号仍缺。`wall_start_ms` 每次缩放前重新设原点，只能用每窗持续时间重算 P95，无法用这个字段对齐宿主事件。
- v2 留档的两个场号进入同一区块顺序分支，排除出本次裁决。40 个五臂块和块后控制仍为 `NOT_RUN_CALIBRATION_GATE`。
- 下一轮先修复采集器和验证宿主时间轴。离线前置通过后，Windows TCG 至多一场诊断。原生 ARM64 和 T23 KVM 独立验收。 [下一步任务书](tasks/t23-video-scale-timeline-and-native-20261123.md)

## 证据

- [预检](../runs/t23-video-scale-tail-calibration-20261123/PREFLIGHT.md)
- [报告](../runs/t23-video-scale-tail-calibration-20261123/REPORT.md)
- [SUMMARY.json](../runs/t23-video-scale-tail-calibration-20261123/SUMMARY.json)
- [独立复算](../runs/t23-video-scale-tail-calibration-20261123/INDEPENDENT-ACCEPTANCE.json)
- [原始串口复算与采集边界](../runs/t23-video-scale-tail-calibration-20261123/RAW-REVIEW.json)
- [宿主窗口](../runs/t23-video-scale-tail-calibration-20261123/HOST-WINDOW.md)
- 原始批次：expriment-perf/runs/t23-video-scale-tail-calibration-20261123T134747Z/

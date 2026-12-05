# T23 帧流水线恢复与滚轮修复（2026-11-23）

## 结论

包验收 **5/5**，从原件独立复算 **12/12**。滚轮探针和 Chromium 追踪通过，P1S 固定四场完成。离线能对账两场的 Viz 绘制到交换确认子链，软件绘制占该段主要耗时。媒体源帧到 Viz、虚拟帧缓冲和宿主的端到端关联仍为 **PARTIAL**，候选保持 `merge_allowed=false`。 [原始证据复算](../runs/t23-frame-pipeline-recovery-20261123/RAW-ACCEPTANCE.json)

## P0-1 滚轮

- 页底负例：scroll_top 2344、max 2344，下一格未移动。
- 中段正例：1172 → 1292，移动 120 px。
- P1S 四场每场 32/32 滚动可见，down/up 各 16，逐次 DOM 位移方向 **128/128** 正确。复位起点为 1172 px，第一条回调位于 1170–1175 px，采集结束位置为 1052–1292 px。页底与中段对照确认了到页底后继续滚动的探针行为。
- 串口每场 32 条 REL_WHEEL，-1/+1 各 16；有符号解析修复了原批负值漏读。
- QMP ack 中位约 0.98–1.0 ms；evdev 收尾锚点仍宽，只作区间。

## P0-2 Chromium trace

- 12 秒标记视频冒烟取得 16,059 条事件，采集器记录 `tracingComplete` 且未报告丢失。按原始事件的 `cat` 字段重算，media 3,863 条、viz 6,209 条。
- 两个诊断窗取得 16,245 / 15,987 条事件，media 类别 3,848 / 3,819 条，viz 类别 5,958 / 5,858 条。单条事件可含多个类别。历史摘要里的 2,048 / 1,870 等数字为事件名子串计数。
- 事件覆盖 VideoDecoderStream、VideoFrameSubmitter、SoftwareRenderer、DisplayScheduler、PipelineReporter。采集窗口含播放前后的操作，事件总数按实际 trace 窗统计。

## P0-3 宿主桌面

- 本轮复看早前 P0-frame 原件，命令含 `-display gtk`，过滤后零窗口匹配 `Expected one visible QEMU window, found 0`。本轮没有另起 GTK 会话，窗口失败原因待核实。
- 当前状态为 `HOST_DESKTOP_UNAVAILABLE`。RFB 记录虚拟帧缓冲可见上界，宿主桌面和物理屏幕时标留空。

## P1S 固定四场

| 场 | 首帧 s | 页面 ms | PSS kB | 打字可见 | 打字 P50/P95 ms | 滚动可见 | 滚动 P50/P95 ms | 视频帧/掉帧 |
|---|---|---:|---:|---:|---|---:|---|---:|
| p1s-light-1 | 56.821 | 14,804.1 | 394,170 | 32/32 | 189.04 / 191.16 | 32/32 | 244.45 / 286.10 | 346/281 |
| p1s-diag-1 | 55.944 | 14,769.8 | 393,826 | 32/32 | 188.60 / 190.64 | 32/32 | 255.15 / 283.96 | 341/282 |
| p1s-diag-2 | 57.695 | 15,327.5 | 394,434 | 32/32 | 191.22 / 248.41 | 32/32 | 255.16 / 285.22 | 345/270 |
| p1s-light-2 | 56.566 | 14,695.8 | 394,139 | 32/32 | 191.01 / 243.38 | 32/32 | 253.99 / 284.09 | 347/283 |

- 诊断命令：启动 683/677 次 transfer/set_scanout/flush，打字 33/34，滚动 244/247，视频 55/57。
- P1R 四场原件继续保留。前几场与 P1S 的逐次滚轮复位和初始几何记录不同，当前数字仅取 P1S 固定四场。

## 离线 Viz 对账

按原 trace 的 flow ID 定位起止，再按进程、线程和 trace 时间戳唯一挂接步骤。两场分别复算 **55 / 57** 条从 `DrawAndSwap` 到 `SwapBuffersAck` 的完整链。每场的 56 / 58 条绘制标记分别只保留 1 / 2 个不同的 JSON `display_trace_id` 值，直接用该字段连接会混帧。原 flow 边在两场分别唯一连接 **783 / 773** 对。

| 指标 | 诊断 1 | 诊断 2 |
|---|---:|---:|
| 完整 DoDrawQuad / 可唯一归入父 DrawAndSwap | 122 / 121 | 126 / 125 |
| DoDrawQuad 墙钟 P95 | 194.609 ms | 188.935 ms |
| DoDrawQuad 墙钟 / 线程时长合计 | 10.558 / 10.528 s | 10.707 / 10.688 s |
| 已归入父段的 quad 时长占完整 DrawAndSwap 墙钟 | 98.31% | 98.31% |
| 聚合开始到发出交换的中位数 | 192.223 ms | 187.449 ms |
| 交换提交后到完成 P50 / P95 | 3.400 / 8.364 ms | 3.945 / 191.655 ms |

长耗时通常出现在交换之前。第二场的交换尾部仍有长等待。媒体端提交事件各有 135 / 131 条带 PTS，只有 72 / 69 个不同 PTS。原片段采集只有浏览器聚合计数和 RFB 色块变化，缺少把特定视频帧连到 Viz 和画面的身份。当前 trace 也未标注最长 `DoDrawQuad` 内的图块材质或像素操作。

## 证据

- [P0 恢复报告](../runs/t23-frame-pipeline-recovery-20261123/P0-RECOVERY.md)
- [P1S 报告](../runs/t23-frame-pipeline-recovery-20261123/P1S.md)
- [P1S-SUMMARY.json](../runs/t23-frame-pipeline-recovery-20261123/P1S-SUMMARY.json)
- [原验收](../runs/t23-frame-pipeline-recovery-20261123/INDEPENDENT-ACCEPTANCE.json)
- [原始证据复算](../runs/t23-frame-pipeline-recovery-20261123/RAW-ACCEPTANCE.json) · [复算器](../runs/t23-frame-pipeline-recovery-20261123/verify-raw.py)
- 原始批次：expriment-perf/runs/t23-frame-pipeline-20261123/recovery-20261123T052920Z/

## 未完成

- 宿主桌面帧号、物理屏幕时标。
- 媒体 PTS 到 Viz 和 RFB 帧码的映射，及长 quad 的具体绘制操作。
- 候选和性能筛查待入场。 [下一轮任务书](tasks/t23-viz-frame-link-20261123.md)

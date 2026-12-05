# T23 帧流水线取证与滚轮探针修复任务书

2026-11-23（香港时间）。接续 T23 帧流水线取证。先修滚轮负载、校准时钟，并打通 Chromium 浏览器级追踪。三项可在现有 RFB 会话内完成。宿主桌面采集按实际窗口条件独立验收。归因闭合后才试一个隔离候选。

## 1. 起点与产物

- 冻结 T23 standard。继续使用同级 `release-20261123/recipient-r2/unpacked/complete/local-finals-t23/`，核验 manifest `ff224150e2a490b4f9531e77174bb822514ebb0c8ad6ef42861b072b37925448`、内核 `e9f55c765022fc4f0095e2c5b08da760600dfe7787bccc60ac561f4bf6003e9b`、盘、页、入口。使用 Windows QEMU TCG、4 vCPU、1280×800，单 QEMU 串行、盘用 snapshot。 [原任务书](t23-frame-pipeline-20261123.md)
- 原批包验收 5/5、独立复核 12/12。四场的第 21–32 次滚轮均无位移对应回显，各场最后记录的位置都是 2281 px。串口每场有 32 条负向滚轮事件。原采集未记录 DOM 滚动上限，页底饱和须用控制场确认。诊断场仅有 QEMU 命令 trace。 [原始复核表](../../runs/t23-frame-pipeline-20261123/INDEPENDENT-ACCEPTANCE.json)
- 在同级 `expriment-perf/runs/t23-frame-pipeline-20261123/recovery-<UTC批次ID>/` 写入改动后的采集器、探针、预登记和新原件。现有批次只读，输出目录已存在时另建批次。记录失败、时钟或像素缺档和 QEMU 正常退出，所有候选均为 `merge_allowed=false`。

## 2. P0-1 修滚轮负载和跨层时钟

复用同级实验区 `runs/t23-display-submit-20261123/collect.py`、`probe.html`、`input-events.c`。改动只作用于新实验副本。

1. 每次先记录 `scrollTop`、`scrollHeight`、`clientHeight` 和方向，证明确实还有下一格的可滚空间。将起点设到中段，再交替上、下滚一格，或在未 arm 时重置中段并等待渲染稳定。重置动作单独记录，随后验证标记稳定、事件已消化，再发带唯一 trial ID 的 QMP 请求。正式试次保留 **32 次**及原 **1.2 s** 期限。
2. 冒烟同场做页底负例与中段正例。先记录页底时 `scrollTop` 与滚动上限，再下一格，验证 evdev 到达但位置无变化。回到中段后同样发一格，验证 evdev、DOM 位移与 RFB 标记。按发送、evdev 到达、DOM 位移、RFB 可见这四级独立记录每次结果。负例单列，正式 32 次保留未位移和超时分母。
3. evdev 的 `value` 按有符号整数解析，分别计数 `REL_WHEEL=-1/+1`，按设备、类型、方向、递增序列和试次核对。事件生成时标与采集线程实际读到时标分别标注时钟域。原解析器的负值回归用已有串口片段验证，四场应各重读到 32 条。
4. 串口时钟响应到达即记录上界，再取日志。浏览器与宿主在窗口前后做多个短往返锚点。保存请求、标记返回、区间宽度、漂移及配对依据。禁止用整份日志读取结束时刻作客机时钟点估计。用已知序列验证时钟和事件关联。区间重叠、时钟域不清或读取观察排序不确定的样本，保留区间和原事件，标记不可用于阶段排序。

## 3. P0-2 先打通 Chromium 诊断追踪

从同级实验区 `runs/t23-video-response/measure.py` 的 `trace_media`、仓库 `tests/input_experience.py` 的 `FirstKeyTrace` 复用 CDP 收集。浏览器级 WebSocket 从 `/json/version` 获取。将桌面窗口定位移出启动 trace 的必经路径，用 RFB 标记核对当前目标。QEMU virtio trace 与 Chromium trace 使用两个独立、可核验的开关。 [CDP Tracing 接口](https://chromedevtools.github.io/devtools-protocol/tot/Tracing/)

做一次 **12 秒带帧号视频**冒烟，固定片源散列 `df33816015f0657a2545c60c737e3e29e1fedba42440d6ab620da1eb0f413c5b`、720p30、1120 px 播放宽度。通过 `Tracing.getCategories` 核验解码、合成、viz、gpu 与时间标记类别，再在播放窗口启停。保存开始/结束标记、完整 `tracingComplete`、数据丢失标志、事件名与数量。验明至少确实抓到可用于分析的媒体和合成事件，注明可用的解码、绘制、交换、完成事件及缺口。仅拿到 QEMU 命令或 Chromium 空 trace 时，保留失败并先修采集。

帧级对账使用源帧码、PTS、`mediaTime`、提交计数与可验证的 trace 帧 ID。取不到同帧身份的区间可单独报告线程热点，阶段排序保持未闭合。绘制和交换可能跨线程或嵌套，按时间线标注重叠。

## 4. P0-3 独立恢复宿主桌面采集

原场命令已请求 `-display gtk`，零匹配也可能来自会话、隐藏状态或窗口过滤。先在可用的交互桌面核对采集器、启动器和 owner 文件所指 QEMU 的 SessionId、窗口站/桌面、进程仍在，以及 QEMU 客户区/DPI。枚举该 PID 的所有顶层窗口，再逐项记录可见状态、宽度、最小化和过滤理由。已有的 `window_rect` 过滤了不可见和窄于 512 px 的窗口。 [Windows 会话 ID](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-processidtosessionid) · [桌面窗口枚举](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-enumdesktopwindows)

在同一 VM 同时启用 GTK 与私有 RFB，暂停已知帧、连续帧码各校准一次。输出两个观测区间、匹配分母、采样缺档和时钟宽度。采集不到就记录 `HOST_DESKTOP_UNAVAILABLE` 和最后一个具体失败点，继续完成滚轮和 Chromium 端的取证。宿主桌面读回与物理屏幕时标各自保留，物理时标缺失时留空。不同显示后端各走独立基准。

## 5. P1 复跑与候选判定

- 滚轮正负控制和 Chromium 追踪冒烟通过后，另起固定四场 **轻采集 → 诊断 → 诊断 → 轻采集**。每场指定页后执行 32 次打字、32 次有滚动余量的滚轮和 12 秒视频。四场产品字节、显示后端、观测终点与负载保持一致。诊断场开启已验明的 CDP trace，另记是否同时采 QEMU trace。轻采集的像素观测口径一致，trace 关闭。未匹配和超时均按原分母报告。
- 用新证据区分解码、合成/交换、虚拟帧缓冲和宿主桌面观测。两场诊断在同一可复查的阶段发现重复等待，差异超出时钟和采样误差，且能指定一个可改变量，才写新候选和机制冒烟。客机阶段若已获得同域完整证据，可在 RFB 可见这一验收范围内继续。涉及宿主的结论保留宿主校准门。
- 候选按原任务书的固定 **2+2** 无重追踪筛查，沿用体验、首帧、页面、renderer、PSS/R55 护栏。达标后再独立 **6+6**，仍由用户批准合入。没有可归因的瓶颈则结束本轮，报告已经闭合的阶段和具体缺口。
- 交付新预检、滚轮试次账本、时钟锚点、trace 原件及事件覆盖清单、宿主窗口预检和独立复算结果。结论同步 OVERVIEW，核验冻结资产及 QEMU 终态。

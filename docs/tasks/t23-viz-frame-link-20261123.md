# T23 视频源帧与 Viz 慢绘制对账任务书

2026-11-23（香港时间）。下一轮先确认约 **190 ms** 的软件绘制耗时落在哪类图块和像素操作，再评估一处可控的改动。原有 Chromium 追踪可离线连接 Viz 侧绘制与交换，两场已有 **55 / 57** 条完整子链。新采集重点补媒体 PTS 到 Viz、RFB 的缺口。

## 1. 起点和执行范围

- 沿用 `release-20261123/recipient-r2/unpacked/complete/local-finals-t23/`，核对 manifest `ff224150e2a490b4f9531e77174bb822514ebb0c8ad6ef42861b072b37925448`、内核 `e9f55c765022fc4f0095e2c5b08da760600dfe7787bccc60ac561f4bf6003e9b`、盘、页和入口。固定 Windows QEMU TCG、standard、4 vCPU、1280×800、现有带帧号的 720p30 WebM 与 1120 px 播放宽度。片源 SHA-256 为 `df33816015f0657a2545c60c737e3e29e1fedba42440d6ab620da1eb0f413c5b`。
- 单 QEMU 串行，snapshot 盘，所有原件留存。使用同级 `expriment-perf/runs/t23-frame-pipeline-20261123/viz-link-<UTC批次ID>/` 的独立采集副本。P1R、P1S 与新批次分别入账。默认入口及分发件保持现状，候选始终 `merge_allowed=false`。
- 复用上轮滚轮正负例与 P1S 的中段复位。以 `geometry_before_trial` 到 `geometry_after` 的方向正确性和可见标记联合验收，另记第一条 DOM 回调时的位置。evdev 保留有符号值与时钟区间，历史 RFB 上界遵循原口径。 [恢复报告](../t23-frame-pipeline-recovery-20261123.md)

## 2. 先离线复用已有链路

1. 使用 `verify-raw.py` 和 P1S 原始 trace。按 trace 中 `Graphics.Pipeline` 的 `s/f` flow ID 找到双端，再按 `(pid, tid, ts)` 唯一锚定步骤。复算 `DrawAndSwap → SurfaceAggregation → SendBufferSwap → PostSubmit → FinishSwap → Ack`，各留一条长帧和一条边界不完整的记录。跳过多义边并记录分母。旧 JSON 的大整数 `display_trace_id` 在多帧重复，使用原始 flow 边；若另采 Perfetto proto，验明整数唯一性后再使用。 [验收原件与摘要](../../runs/t23-frame-pipeline-recovery-20261123/RAW-ACCEPTANCE.json) · [Chromium GraphicsPipeline 字段](https://chromium.googlesource.com/chromium/src/base/+/4de3e9aecf152e0853d599b86b80f3d3903558b7/tracing/protos/chrome_track_event.proto)
2. 用同进程、同线程及区间包含，把 `SoftwareRenderer::DoDrawQuad` 放回父 `Display::DrawAndSwap`。分别复算墙钟、线程执行时间、绘制前等待、渲染后交换确认，并报告 P95。若区间重叠，以区间并集复算。已知聚合开始到发交换的中位数约 **192 / 187 ms**，交换提交后到完成的中位数约 **3.4 / 3.9 ms**，第二场交换尾部 P95 约 **192 ms**，分开说明。
3. 媒体端从 `VideoDecoderStream::Decode` 的 `b/e` 配对和 `VideoFrameSubmitter::SubmitFrame` 的 PTS 解析解码、提交样本。限定活跃媒体实例和播放窗口，记录边界截断与复用 ID。用 `ffprobe` 导出固定片源帧 PTS，区分同 PTS 的多条调用、实际浏览器提交数和各层可见帧。旧 trace 两场分别有 **135 / 131** 条带 PTS 的提交事件，仅 **72 / 69** 个不同 PTS，保留这两个分母。

## 3. 新采集只补缺失的链接

固定 **1 场校准、2 场独立诊断**。每场先完成指定页、PSS/R55、QMP 和截图检查，再使用同一帧号码探针。每场诊断均含一个暂停控制窗和一个 **12 秒**播放窗，记录实际分辨率、宽度、媒体时长、浏览器渲染后端。暂停数据用于解释活动来源，正式性能比较使用相同播放条件。

- **画面身份。** 从同级实验区 `runs/t23-video-response/` 复用帧码解码，RFB 从实际帧码条读出 source frame ID，报告无效码和值相同的重复采样。浏览器逐次记录 `requestVideoFrameCallback` 的 `mediaTime`、`presentedFrames`、提交时标和可用的解码时长。暂停固定帧验证源编码、浏览器 PTS 和 RFB 坐标一致。播放前后写独立 trace 窗口标记与短时钟锚点。两处采样之间只给观测区间，未采到的帧留在分母。 [视频帧回调口径](https://wicg.github.io/video-rvfc/)
- **具体慢操作。** 先检查现有 Quad 事件、跟踪类别和 Chromium 同版本源码能否提供图块材质、源/目的矩形、像素格式、转换或缩放重用情况。P1S 的 `DoDrawQuad` 本身没有这些参数。必要时只给一处已定位的绘制分支加诊断时标或计数，另行登记诊断构建。结合暂停/播放和同帧链验证高耗时是否跟随该分支。记录 trace 完成标志、数据丢失状态和新增采集开销。
- **宿主终点。** 有交互桌面时继续按原任务书核验窗口 PID、SessionId、客户区和双端帧码。没有桌面样本时仍做客机同域和 RFB 对账，宿主与物理屏幕时标留空。 [宿主校准流程](t23-frame-pipeline-recovery-20261123.md)

## 4. 候选准入和性能护栏

两场都出现同一种可复查的慢绘制操作，且能连回固定素材、同一 Viz 画面链或已验证的同线程因果区间，才选一项单变量改动。滚轮、键入和视频尺寸、素材、像素及功能均沿用原验证口径。优先调查该操作是否存在重复的像素转换、缩放或拷贝，只有实际命中后才改相应分支。若缺少归因，封存诊断并保留已闭合的阶段。

候选先冒烟看同帧机制，再关闭重追踪做固定 **2+2**。首帧 **+1.2%**，页面、renderer、PSS 各 **+2%**，R55 绝对门与之前相同。输入超时不能增加，P95 允许回退为 **5% 或 20 ms** 中较宽者，视频掉帧最多增加 **2 个百分点**、回调最多减少 **5%**。同一输入两对均快至少 **10% 且 30 ms**，或视频掉帧两对均减少至少 **5 个百分点**，且全过护栏后，才开独立 **6+6** 复验。合入按独立授权和完整验收处理。 [原筛查协议](t23-frame-pipeline-20261123.md)

交付两份原始 trace、帧号与 PTS 对账、逐帧区间、弱匹配或缺档分母、窗口预检、候选裁决及独立复算。同步 OVERVIEW 并核验冻结资产和 QEMU 终态。

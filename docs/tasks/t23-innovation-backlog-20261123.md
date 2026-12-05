# T23 创新点 backlog（2026-11-23）

状态为 **P2-1 机制通过，2+2 体验筛查未过；P2-2 现场按键与归档已验收**。P2-3 保留待测。后续实验使用独立目录和冻结基准，优先完成 11-25 的哈希、QEMU 和交接清单收尾。 [验收报告](../t23-display-submit-20261123.md)

## 方向判断

最值得试的加速点是 x-kernel 的 2D 显示提交路径；最值得做成创新演示的是把一次按键、滚动或掉帧同时挂到宿主、客机和 Chromium 三端。两条可以一起做，先在现有 WSL / TCG 上验证，ARM64 KVM 仍标未采证。

## P2-1 减少 2D 显示提交的同步往返

- 观察对象：`present_resource` 每个帧依次等待 `TRANSFER_TO_HOST_2D`、`SET_SCANOUT`、`RESOURCE_FLUSH`；DRM 上层提交的是整张 framebuffer 矩形。
- 第一步只做取证，不改内核：冻结 T23，在用户态统计连续帧里同一显示资源、同一矩形重复 `SET_SCANOUT` 的次数；分别在打字、滚动和视频播放场景计数。
- 若频率高，再做**只跳过冗余 SET_SCANOUT** 的隔离候选：固定 14+14 交错，失败场保留分母；同时验证换窗口、改尺寸和像素正确性。
- 收益口径：输入到可见回显 P95、掉帧率、每帧显示命令数；同时保留输入到下一帧的原始时标。
- 证据入口：`x-kernel` 提交路径（`line 192`）、DRM 整帧调用（`line 1477`）、QEMU virtio-gpu 实现。

## P2-2 跨层演示升级为可点击的回放

- 现场按一次键或滚一次，界面沿同一时间线显示：宿主注入 → 客机输入 → Chromium 处理 → QEMU 帧缓冲可见变化。
- 另放一场历史慢档对照。现有演示已经能回放 epoll 与 GPU 通道，新价值在于把低延迟改动和用户看得见的结果对上，并显示时钟对齐误差。
- 可进一步区分宿主窗口实际显示的延迟；若帧缓冲更新更快，再区分 Chromium 合成与 QEMU 显示环节。
- 现有材料：`demo/cross-layer/README.md`、Perfetto 多时钟对齐。

## P2-3 把 3D 和视频解码作为后续两条路线

- KVM 解决 CPU 虚拟化；VirGL / Venus 解决虚拟 GPU 渲染；视频硬解还需要独立的媒体链路。
- 现有源码已明确 DRM 是 KMS 显示路径，缺少 render node 和命令提交，因此仅给 QEMU `-gl` 参数不足以打通 3D。
- 拿到合适宿主后，先用最小 EGL/WebGL 像素读回确认 3D，再测本地视频解码、合成和显示分段；决定优先补哪层。
- 参考：`x-kernel` DRM 设计（`line 50`）、QEMU virtio-gpu 后端、ChromexOS virtio-media。

## P2-4 独立视频软件缩放模块

- 把视频缩放作为独立创新项，沿用 Fast2D 的显式选择思路。模块已有单独入口，使用单独的实验产物和验收数据。面向真实播放的开关需在实际 Chromium 接入验收后才可作为发布选项。 [模块源码与运行方式](../../demo/video-scale/README.md)
- 取证从 Viz 线程的双线性采样热点开始。固定同一 1120×560 可见区域的合成片对照中，两场 1:1 绘制 P95 均低约 98%。这项数据用于定位缩放开销。 [等面积证据](../t23-viz-bilinear-20261123.md)
- 原型保留同一缩放比例、坐标与定点双线性舍入，从相邻输出行复用水平插值结果。它复用几何表，每帧重新建立已缓存行的身份。之后接入只覆盖证据支持的整图轴对齐场景，其他画面走 Chromium 原有绘制路径。
- 通用版及 ARM64 NEON 版均通过逐像素对账。x86-64 WSL 的两批单帧中位数分别改善 19.28% 和 31.11%。T23 ARM64 TCG 在两批各 12 对均维持直接实现优势，行复用版分别慢 24.42% 和 9.69%。状态为独立原型，暂不准入发布。 [两版对照汇总](../../runs/t23-video-scale-20261123/SUMMARY.json)
- 发布验收分别覆盖常规 T23、Fast2D 与将来的独立视频入口。视频对照用真实纹理与字幕逐帧比较实际 Chromium 像素，并检查掉帧、键鼠延迟、首帧、页面与 PSS。原型单帧数据单列。
- 下一轮先用同次启动内的 A/A 与拆分对照定位 ARM64 回退，通过单帧验收后再进入真实 Chromium。 [执行任务书](t23-video-scale-arm64-next-20261123.md)
- 该轮启动与像素验收通过，两场 A/A P95 均越线，性能归因保持待验。下一轮先校准有相同计时入口的 A/A、D/D，通过后同场配对 A–E。 [验收修订](../t23-video-scale-arm64-next-20261123.md) · [计时校准任务书](t23-video-scale-timing-calibration-20261123.md)
- 校准场的单帧 A/A 在门内，四帧 A/A 与 D/D 的 P95 分别为 **9.62% / 17.80%**。状态保持计时校准未过，候选 NONE。 [校准结果](../t23-video-scale-timing-20261123.md)
- 下一独立批次以单帧延迟为主指标，按固定分母重复单帧控制，通过后同场比较五臂。 [单帧复验任务书与模块自评](t23-video-scale-single-frame-20261123.md)
- 单帧复验两次冷启动和像素验收通过，A/A 与 D/D 的 P95 四组均越线。五臂正式计时未运行，候选 NONE。下一步先做长尾定位，保留原 3% / 5% 校准门。 [原始账本复算](../t23-video-scale-single-frame-20261123.md) · [长尾定位任务书](t23-video-scale-tail-calibration-20261123.md)
- 长尾定位两场各 96 对，原掩码和设置 CPU0 的区块均未过门。宿主时标未对齐，候选 NONE。先验收共用时间轴、完整掩码与逐窗身份，再决定宿主诊断和原生 ARM64 验证。 [长尾验收](../t23-video-scale-tail-calibration-20261123.md) · [时标与实机任务书](t23-video-scale-timeline-and-native-20261123.md)
- session 9 的共用时间轴已从串口复核。宿主调度事件、逐窗 vCPU 与校验器负例仍待闭合。下一步先离线复算与宿主自检，原生 ARM64 到位后另批验证。 [时标诊断](../t23-video-scale-timeline-20261123.md) · [后续取证任务书](t23-video-scale-capture-readiness-20261123.md)

## 11-25 前的取舍

优先做 **P2-1 的“统计显示命令 + 扩展现有回放”**。即使重复 `SET_SCANOUT` 不够多，命令计数也能说明掉帧发生在 Chromium 合成、客机到宿主的显示提交，还是更后面的显示环节。若命令确实冗余，就得到一个**小而明确、能用真实交互验证的内核优化**。

## 启动前置

1. P0-1/P0-2/P0-4 的验收已完成并留档。
2. 新候选只放隔离目录，冻结资产哈希不变。
3. 预登记样本量和失败处理；不与旧批次拼接。
4. 任何默认入口或发布包切换仍需用户单独批准。

## 静态定位（2026-11-23，只读）

- 提交入口：kernel/drivers/devices/virtio/src/gpu.rs 的 present_scanout_resource（97–102）进入 present_resource（192–208）。
- present_resource 无条件顺序发送 TRANSFER_TO_HOST_2D、SET_SCANOUT、RESOURCE_FLUSH；每个都是一个阻塞的 host round trip，QUEUE_SIZE=2 只容一对请求/响应。
- 源码注释（193–198）说明三条命令不能合并成单描述符链：控制队列深度只够一对，且 TRANSFER_TO_HOST_2D 必须先于 SET_SCANOUT 完成。这与“减少同步往返”的方向一致，但第一步应先证明 SET_SCANOUT 存在重复。
- 设计说明：kernel/drivers/devices/virtio/docs/design.md:348；安全说明 security.md:151。
- 兄弟路径已确认：io/fbdevice/src/lib.rs:191–204 的 fb_present 在 /dev/fb0 写入和 FBIOPAN_DISPLAY 时调用；io/drmdevice/src/card0.rs:1477–1498 的 present_fb 在每次 flip 时调用。两者都无条件进入 present_resource，且矩形恒为整帧。

## 候选设计草案

1. 只在 present_resource 内增加 last_present 缓存：resource_id、rect、scanout_id。
2. 仅当三者与上次完全相同、且中间没有 create/destroy/attach/detach/scanout 变更时，跳过 SET_SCANOUT；TRANSFER_TO_HOST_2D 与 RESOURCE_FLUSH 始终保留。
3. 任何 destroy_resource、create_resource、set_scanout 外部调用、reset 或 scanout 切换都清空缓存。
4. 单变量隔离候选；固定 14+14；先证明每个场景的 SET_SCANOUT 调用次数确实下降，再看首帧、页面、输入回显、掉帧和 PSS。
5. 若调用次数不降或收益在噪声带，按 MITIGATION_NOT_SUPPORTED 收口，不合入。

## 观察面

- 显示命令计数：每帧 TRANSFER_TO_HOST_2D / SET_SCANOUT / RESOURCE_FLUSH 次数。
- 输入到可见回显 P95、掉帧率、首帧、页面加载、峰值 PSS。
- 失败场保留分母；不与旧批次拼接。


## P2-1 首次命令统计（2026-11-23）

- 单次 standard 诊断启动的 QEMU trace：xfer 667、set_scanout 667、flush 667。计数覆盖全段日志，导航边界和单命令耗时待同步采样。
- set_scanout 唯一绑定 1 个（scanout 0 / resource 0x1001 / 1280x800），重复 666 次，相邻完全相同 666 次。
- 只覆盖页面加载；打字、滚动、视频三类负载仍待补。QEMU trace 无每条命令耗时。
- 原件：delivery-20261123/audit/p2-trace/（trace.log、P2-1-TRACE.json、P2-1.md）。
- 状态：P2-1 FIRST_TRACE_DONE；未做候选，merge_allowed=false。


## P2-2 低成本取证（2026-11-23）

- 已盘点现有输入探针、首键分段、帧缓冲和跨层演示原件，缺口是宿主/客机/Chromium/QEMU 缺少共同 trial id 与并列时标。
- 设计见 delivery-20261123/audit/P2-2.md；未改演示代码。
- 状态：P2-2 DESIGN_ONLY。


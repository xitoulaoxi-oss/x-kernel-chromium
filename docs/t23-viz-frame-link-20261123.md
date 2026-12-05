# T23 视频源帧与 Viz 慢绘制实测（2026-11-23）

正式 T23 standard 及原分发包散列沿用。校准一场、独立诊断两场在同一 Windows TCG/4 vCPU/1280×800 口径下串行完成，均通过指定页、renderer、内存与 QMP 检查。三场打字与滚动各 72/72 可见，滚动逐次位移方向全部正确。独立复算 9/9。

## 源帧对账

本机沿用现有 FFmpeg 的 showinfo，从原 WebM 逐帧导出 660 个整数 PTS，时基 1/1000。连续播放时从 RFB 直接解码视频帧条；浏览器以 rVFC mediaTime 对源 PTS。RFB 未采到的帧保留缺档。

| 场 | 浏览器已识别源帧 | RFB 已识别源帧 | 浏览器与 RFB 精确匹配 | 同 PTS 同时有解码及提交事件 |
|---|---:|---:|---:|---:|
| 校准 | 63 | 57 | 56 | — |
| 诊断 1 | 60 | 51 | 50 | 50 |
| 诊断 2 | 60 | 51 | 51 | 51 |

三场暂停时，浏览器与 RFB 均识别源帧 0。播放时 RFB 有效读回分别 121/110/110 次，重复帧码 64/59/59 次，无非法帧码。两场诊断解码 b/e 配对分别为 347/344，源帧号通过整数 PTS 与解码、提交事件对账。RFB 可见起点在上一个不同帧的读取请求和首次读到本帧的回执之间。

## Viz 和候选裁决

旧原始 trace 复算 55/57 条完整 Viz 链，已留最长与不完整边界示例。本轮用四个 Chromium 用户时标划分暂停和播放。两场暂停窗内均无 DoDrawQuad，播放窗各有 122 条完整 DoDrawQuad，两场各 55 条超过 33.333 ms。

| 指标 | 诊断 1 | 诊断 2 |
|---|---:|---:|
| Chromium 原始事件 | 16,500 | 16,709 |
| DoDrawQuad 墙钟 P95 | 190.221 ms | 190.055 ms |
| DoDrawQuad 线程时长 P95 | 190.015 ms | 189.141 ms |
| 播放窗完整绘制至交换确认子链 | 55 | 55 |
| 聚合开始至发交换 P50 | 190.151 ms | 188.887 ms |
| 交换提交后至完成 P50 | 3.868 ms | 3.774 ms |

带 Skia 类别的追踪也没有在长 DoDrawQuad 内给出材质、像素分支或可作为父子的内部事件。同版本 Chromium 142.0.7444.59 上游源码的 DoDrawQuad trace 宏无参数，覆盖纹理、平铺、图片、实体色等分派。源码与获取链接保存在原始目录。媒体 PTS 和画面已有强对账，Viz 内部已有独立 flow 链，仍缺唯一 PTS → Viz 的跨段关联。现有证据不足以归因到转换、缩放或拷贝。裁决为诊断证据接受，候选未准入，merge_allowed=false。

## 宿主桌面独立冒烟

另用同一包启动可见 GTK 与私有 RFB。QEMU owner 与采集器均为 SessionId 1，采到同一 QEMU 窗口的标记和像素。暂停窗 96 次桌面采样均为源帧 0，与 RFB 一致。播放窗 547 次采样无非法帧码，桌面与 RFB 各识别 57 个源帧，两者逐帧全部相符。GTK 这场启动验收通过。桌面与虚拟帧缓冲使用各自的观测时刻，物理屏幕时标未采。GTK 作为单独冒烟，性能结果不拼入 headless 的两个诊断场。

## 原件

同级实验区为 `expriment-perf/runs/t23-frame-pipeline-20261123/viz-link-20261123T074747Z/`。其中包含四场原始账本、两份 Chromium trace、完整匹配的 PTS 和 RFB 区间、GTK 帧码样本、窗口 PID 及源 PTS 表。机器摘要只摘入仓库，不重复分发媒体或原始追踪。

- [固定三场验收](../runs/t23-viz-frame-link-20261123/ACCEPTANCE.json)
- [Viz 链与源帧区间实例](../runs/t23-viz-frame-link-20261123/EXAMPLES.json)
- [GTK 桌面端点验收](../runs/t23-viz-frame-link-20261123/HOST-ENDPOINT-ACCEPTANCE.json)
- [Chromium 142.0.7444.59 软件绘制上游源码](https://raw.githubusercontent.com/chromium/chromium/142.0.7444.59/components/viz/service/display/software_renderer.cc)

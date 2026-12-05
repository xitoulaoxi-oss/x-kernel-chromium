# T23 在 ARM64 Linux 上运行

从仓库根目录运行。需要 `qemu-system-aarch64` 和 Python 3.11 或更新版本。完整验收还需要 Python 的 Pillow。把 T23 的清单、内核、客机盘和运行文件作为完整包带到目标机。

```bash
# 默认测量模式（单独接口 --fast-2d，面向指定 2D 评测页面）
python3 -B host/t23_linux_host.py --accel kvm --fast-2d --check-only
python3 -B host/t23_linux_host.py --accel kvm --fast-2d

# 通用兼容模式（standard）
python3 -B host/t23_linux_host.py --accel kvm --check-only
python3 -B host/t23_linux_host.py --accel kvm
```

第一条命令验证包哈希，并运行一次暂停状态的空虚拟机，验证该 QEMU 实际启用了 KVM。若包放在其他位置，加上 `--package /path/to/T23`。KVM 使用 `virt,gic-version=host` 和 `-cpu host`，当前用户需要读写 `/dev/kvm`。在 x86 宿主上请求 AArch64 KVM 会直接失败。

完整验收使用 T23 的客机盘、指定页和现有采集逻辑。QEMU 以快照模式挂载客机盘。输出默认位于仓库的 `runs/t23-linux/`，每场包括 `preflight.json`、实际 QEMU 参数、`acceptance.json`、串口和截图。`acceptance.json` 里的 `shutdown.query_kvm.enabled` 记录完整启动时的加速器状态。

## 同机启动对照

```bash
python3 -B host/t23_linux_compare.py --pairs 6 --gic-version 3 --fast-2d
python3 -B host/t23_linux_compare.py --pairs 6 --gic-version 3
```

两条命令分别比较默认测量模式 `Fast2D`（通过单独接口 `--fast-2d` 触发）与通用兼容模式 `standard`。每批先预检两个加速器，再按 TCG → KVM、KVM → TCG 的顺序交错，默认各 6 场。两组使用同一显式 GIC 版本、同一个 T23 包、内存、核心数和设备。TCG 使用 `cortex-a72`，KVM 使用 `host`，结果衡量两种实际启动配置。若目标机预检表明应使用 GICv2，两组都用 `--gic-version 2`。

每批保留完整计划、各场实际 QMP 状态、失败场次和原始验收报告。汇总列出每组有效场数、中位数、最慢场或最高值，以及均有效配对的逐对百分比变化。变化按 `KVM / TCG - 1` 计算。可用 `--tcg-aa` 单独检查本机采集流程。比较代码候选时固定加速器、启动模式、客机盘、页面和设备。 [T23 Windows 入口](../submission/local-finals-t23/README.md)

## 视频与按键回显

将实验目录 `t23-video-response` 中的 `probe.html` 和 `motion.webm` 一起复制到目标机。用与启动对照相同的 GIC 版本，分别运行两种加速器。

```bash
python3 -B host/t23_linux_host.py --accel tcg --gic-version 3 --video-assets /path/to/t23-video-response
python3 -B host/t23_linux_host.py --accel kvm --gic-version 3 --video-assets /path/to/t23-video-response
```

该诊断在指定页驱动结束并采集截图后播放本地 720p30 视频。记录 Chromium 报告的掉帧，两段共 32 次按键，以及 1.2 秒内出现在 QEMU 虚拟帧缓冲的回显次数。回显采用私有 Unix 套接字上的原始像素采集，计时终点为虚拟帧缓冲。P95 上界使用包含超时次数的排序，只有观测次数足以覆盖 P95 才输出数值。逐次数据位于该场的 `measure/probes/<run-id>/video.json`。启动性能批次使用上节入口。 [RFB 协议](https://www.rfc-editor.org/rfc/rfc6143.html)

# T25 Chromium 决赛运行环境

本包在 x-kernel 上运行 Xorg/JWM 和 Chromium 142，包含 2 GiB AArch64 客机镜像、发布内核、指定测试页及一键验收入口。QEMU 使用快照。Fast2D 是指定 2D 页面默认测量模式，显式使用 `-Fast2D` 或 `--fast-2d`。省略模式参数进入 standard 通用兼容模式。

当前正式版为 **T26 Watchdog Off v2**，启动文件为 `xk-t26-crashpad.bin`（`kernel/xk-t26-crashpad.bin`）。编译关闭两项 watchdog，保留 T26 Crashpad，并加入 ext4/JBD2 的日志缓冲分配回退。 [配置差异](patches/x-kernel-t26-watchdog-off-v2.config.diff) · [ext4 回移](patches/x-kernel-t26-watchdog-off-v2-ext4.patch) · [七轮验收](evidence/t26-watchdog-off-v2/comparison.json)

[内核补丁](patches/x-kernel-t26-crashpad-ptrace.patch)基于 x-kernel 提交 `8aafd1b`（`baseline-pss-slice-12`）。[T26 诊断证据](evidence/README.md#t26-crashpad)记录客机自测、原生转储校验和 Fast2D 回归。

## Windows PowerShell

在运行包根目录执行。

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\run.ps1 -Fast2D -CheckOnly
powershell -NoProfile -ExecutionPolicy Bypass -File .\run.ps1 -Fast2D
powershell -NoProfile -ExecutionPolicy Bypass -File .\run.ps1 -CheckOnly
powershell -NoProfile -ExecutionPolicy Bypass -File .\run.ps1
```

## Linux ARM64 KVM

```sh
sh run.sh --accel kvm --fast-2d --check-only
sh run.sh --accel kvm --fast-2d
sh run.sh --accel kvm --check-only
sh run.sh --accel kvm
```

环境要求与 TCG 入口见 [Linux 运行说明](LINUX.md)。运行文件和实测证据的完整性清单见 [manifest.json](manifest.json)；其中清单文件本身的校验值由外层交付报告记录。

## T25 原内核的 Kylin D3000M ARM64 KVM 实测

T25 在 Kylin V10 SP1、QEMU 11.1.3、4 vCPU、4 GiB、GICv3 下以快照运行。正式批次按区块交错运行 D6-001、T24 两模式和 T25 两模式，每组均为 5/5 有效启动。百分比为同组中位数改善。

| 指标（中位数） | D6-001 | T25 Fast2D | T25 standard |
| --- | ---: | ---: | ---: |
| QEMU 启动至首次内容绘制 FCP | 26.709 s | 7.570 s（对 D6 +71.66%，对 T24 Fast2D +42.53%） | 7.884 s（对 D6 +70.48%，对 T24 standard +41.68%） |
| 导航至 loadEventEnd | 2,640.2 ms | 487.0 ms（对 D6 +81.55%，对 T24 Fast2D +7.99%） | 950.9 ms（对 D6 +63.98%，对 T24 standard +14.71%） |
| QEMU 启动至 renderer 就绪标志 | 126.627 s | 8.106 s | 8.410 s |
| NET_T0 至 renderer 就绪标志 | 118.806 s | 7.183 s | 7.514 s |
| QEMU 启动至 renderer PID 创建（估计） | — | 7.529 s | 7.261 s |
| 六轮峰值 PSS / 后五轮峰值 | — | 401,571 / 371,046 kB | 401,227 / 371,096 kB |
| R55 客机峰值已用内存 | 0.925 GB | 1.119 GB | 1.118 GB |

T25 的标准兼容和 Fast2D 模式均通过 F2 14/14，首个滚轮刻度通过。Fast2D 的 F4 长稳持续 1,800.2 s，Ctrl+R 刷新 10/10，心跳 31/31，崩溃和 OOM 均为 0。OOM 观察使用串口及 Chromium 日志。

[证据索引](evidence/README.md) · [正式批次汇总](evidence/formal-kvm/summary.json) · [F2 Fast2D](evidence/f2-kvm/fast2d/f2-verdict.json) · [F2 standard](evidence/f2-kvm/standard/f2-verdict.json) · [F4 Fast2D](evidence/f4-kvm/fast2d/stability30.json)

## Niri HiDPI 桌面展示

Niri / VirGL 桌面在同一 Kylin ARM64 KVM 主机上完成三个分辨率的 Stage 5 验证。各输出刷新率均为 120 Hz。

| 预设（缩放） | 冷启动 | Waguri | Sonic | Fluid（帧率 / 变化率） | osu!（变化率 / 数据库字节） | 结果 |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| 1920×1080（1.0×） | 17.631 s | 3.95 FPS | 6.41 FPS | 2.6 FPS / 65.5% | 27.1% / 4,427,520 B | PASS |
| 2560×1440（1.25×） | 18.972 s | 3.99 FPS | 6.55 FPS | 3.4 FPS / 73.9% | 48.6% / 4,573,696 B | PASS |
| 3840×2160（2.0×） | 27.801 s | 2.64 FPS | 5.31 FPS | 2.5 FPS / 79.5% | 16.5% / 4,373,892 B | PASS |

4K 为现场主展示，整数缩放下 Overview 正常。2K 的 1.25× 分数缩放会使 Overview 的 Fluid 缩略图出现横向条纹，聚焦窗口清晰。

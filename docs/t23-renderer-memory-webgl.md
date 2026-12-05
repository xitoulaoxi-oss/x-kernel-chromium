# Renderer、PSS 与 WebGL 报告（2026-11-23）

本报告只整理已有原件，不新增性能主张。权威数字见 [t23-current-numbers.md](t23-current-numbers.md)。

## renderer 创建

- 时标来源：CDP SystemInfo.getProcessInfo 报角色，pid 与 stat22 入 PSS 成员清单；不使用命令行关键字选 pid（客机 renderer 复用 zygote 的 cmdline）。
- T23 对 D6-001：standard 原批 1.05%、独立复跑 0.34%；Fast2D 原批 2.01%、独立复跑 0.81%。都在噪声带附近，不计入优化档位。
- 原件：runs/t23-submission-20261125/first-runnable-comparison/summary.json、first-runnable-comparison-rerun/summary.json。

## PSS 与整客机 R55

- T23 默认彩排：进程峰值 PSS 424,390 kB；整客机 R55 峰值 1,132,130,304 B；QMP 退出 0.219 s。
- 发布对照批：T23 峰值 PSS 中位数 394,616.5 kB；同批基线 394,955 kB。
- 两模式对照：标准 394,360.5 kB，Fast2D 394,823 kB；差异在采样噪声内。
- D6-001 的 PSS 为空值（旧内核无 smaps_rollup），保留 PSS_UNAVAILABLE，不用 RSS 或 QEMU 工作集代填。
- 1.209 GB 是另一 GPU 实验的整客机记录，不是本报告 R55 值。
- 原件：runs/t23-submission-20261125/local-rehearsal/summary.json、submission/local-finals-t23/evidence/release-screen.json、runs/t23-submission-20261125/first-runnable-comparison/summary.json。

## WebGL

| 配置 | WebGL1/2 | 证据 |
|---|---|---|
| T23 默认（standard） | 不可用 | 默认 SwANGLE 报 Vulkan 扩展错误，gl=disabled；runs/t23-submission-20261125/webgl-x11-evidence/summary.json |
| T23 Fast2D（2x2 隔离） | 不可用 | 两臂 WebGL1/2 均未创建；runs/t23-championship-20261119/webgl-2x2/summary.json |
| Mesa 合成关闭 | 不可用 | llvmpipe GL 已加载，但 WebGL1/2 被 Chromium 阻止；runs/t23-submission-20261125/webgl-x11-recovery/summary.json |
| Mesa + --ignore-gpu-blocklist（隔离正对照） | 可用 | WebGL1/2 读回 RGBA [255, 0, 0, 255]，错误码 0；只覆盖诊断配置，不是发布默认 |

## 边界

- 不声称发布配置的 WebGL 可用，也不声称 GPU 根因已修复。
- 不声称真实 Chromium 崩溃的完整栈或 minidump；受控故障只做到单帧符号。
- 不把 Fast2D 的 2D 页收益外推到 WebGL 或 3D。

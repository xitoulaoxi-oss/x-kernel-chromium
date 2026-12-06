# x-kernel Chromium Runtime

This project builds and runs Chromium on the ARM64 x-kernel operating system with Xorg and JWM. It provides reproducible startup, page load, and memory benchmarks under QEMU. Use KVM or TCG on ARM64 Linux, or TCG on x86-64 Windows and Linux. The full runtime includes a graphical launcher, a Niri desktop demo, and an ARM64 app store.

面向 AArch64 平台运行 x-kernel、Xorg、JWM 与 Chromium 的系统构建、跨层优化与自动化评测仓库，支持 ARM64 Linux（KVM / TCG）与 Windows / Linux x86_64（QEMU TCG）。

当前正式跑分使用 **T26 Watchdog Off v2**，保留 Crashpad 与 ext4 日志缓冲分配回退。麒麟 ARM64 KVM 上完整验收 7/7，每轮 11/11。[当前交付说明](submission/README.md) · [验收数据](submission/local-finals-t23/evidence/t26-watchdog-off-v2/comparison.json)。

## 下载正式运行包

[T26 Watchdog Off v2 · GitHub Releases](https://github.com/xitoulaoxi-oss/x-kernel-chromium/releases/tag/t26-watchdog-off-v2)

- [ARM64 KVM 跑分包（约 446 MiB）](https://github.com/xitoulaoxi-oss/x-kernel-chromium/releases/download/t26-watchdog-off-v2/t26-watchdog-off-v2-kvm.tar.gz) · [SHA-256](https://github.com/xitoulaoxi-oss/x-kernel-chromium/releases/download/t26-watchdog-off-v2/t26-watchdog-off-v2-kvm.tar.gz.sha256)。包含正式内核、客机镜像和跑分脚本。宿主需安装 QEMU、Python 3.8+ 和 Pillow，并允许访问 `/dev/kvm`。
- [完整运行版下载脚本](https://github.com/xitoulaoxi-oss/x-kernel-chromium/releases/download/t26-watchdog-off-v2/download-t26-release.sh)。下载两卷并复原正式 ZIP，包含图形启动器、Niri 桌面、应用商店和跑分环境。

**跑分包**在 ARM64 Linux 的下载目录执行：

```sh
curl -fLO https://github.com/xitoulaoxi-oss/x-kernel-chromium/releases/download/t26-watchdog-off-v2/t26-watchdog-off-v2-kvm.tar.gz
curl -fLO https://github.com/xitoulaoxi-oss/x-kernel-chromium/releases/download/t26-watchdog-off-v2/t26-watchdog-off-v2-kvm.tar.gz.sha256
sha256sum -c t26-watchdog-off-v2-kvm.tar.gz.sha256
tar -xzf t26-watchdog-off-v2-kvm.tar.gz
cd finals-t25
sh run.sh --accel kvm --fast-2d --check-only
sh run.sh --accel kvm --fast-2d
```

Standard 模式省略 `--fast-2d`。下载**完整运行版**后，从解压目录运行启动器：

```sh
curl -fLO https://github.com/xitoulaoxi-oss/x-kernel-chromium/releases/download/t26-watchdog-off-v2/download-t26-release.sh
sh download-t26-release.sh
unzip XKernel-T26-Finals-20261201-Watchdog-Off-v2.zip
cd XKernel-T26-Finals
./start-launcher.sh --tab t25
```

也可手动下载 [第 1 卷](https://github.com/xitoulaoxi-oss/x-kernel-chromium/releases/download/t26-watchdog-off-v2/XKernel-T26-Finals-20261201-Watchdog-Off-v2.zip.part01)、[第 2 卷](https://github.com/xitoulaoxi-oss/x-kernel-chromium/releases/download/t26-watchdog-off-v2/XKernel-T26-Finals-20261201-Watchdog-Off-v2.zip.part02)和 [原 ZIP 校验和](https://github.com/xitoulaoxi-oss/x-kernel-chromium/releases/download/t26-watchdog-off-v2/XKernel-T26-Finals-20261201-Watchdog-Off-v2.zip.sha256)。按顺序用 `cat` 合并两卷后执行 `sha256sum -c XKernel-T26-Finals-20261201-Watchdog-Off-v2.zip.sha256`。

## 仓库目录

| 路径 | 内容与用途 |
| --- | --- |
| `kernel/` | x-kernel Rust 内核源码、KVM/TCG 平台适配与调度/虚拟内存/IPC 模块 |
| `build/` | 内核构建配置与启动链驱动脚本（含 `standard/` 优化脚本与 `Fast2D` 脚本） |
| `guest/` | 客机 Xorg、JWM、输入初始化与 CDP 观测探针 |
| `host/` | 宿主启动调度器（`t23_linux_host.py`、`mode_staging.py`）、QMP 采集与门校验 |
| `pages/` | 指定评测 HTML 页面 |
| `tests/` | F2 功能门禁、F4 30 分钟长稳、交互体验回归与一键交付验收套件 |
| `submission/` | T26 跑分源码、正式评测页、补丁与验收证据 |
| `patches/` | 上游社区补丁存档与状态记录 |
| `rootfs/` | 客机根文件系统构建脚本与基础配置 |
| `docs/` | 构建指南、性能指标、Linux/KVM 使用说明与实验总结 |
| `evidence/` | 历史阶段性实测证据归档 |
| [OVERVIEW-20261111.md](OVERVIEW-20261111.md) | 项目技术路线、各阶段实验演进与全量实测汇总 |

## T23 历史基准摘要

- **稳定性与功能闭环**：内核合入 epoll 恢复注册修复，同机交错冷启动 **36/36**（同配置基线 29/36，Fisher `p=0.005667`）；F2 单会话功能链 **14/14**（双窗口、键盘、鼠标、JS、CSS）；F4 长稳 **30 分钟（1800.86 s）10/10 轮次加载零崩溃**；受控双窗口（`pos 0` / `pos 1`）键入 32/32、点击 18/18（误差 `0.0 px`）、拖拽 3/3 与滚轮交互全通过。
- **双模式性能优化**（相对首个可运行基线 D6-001，保留全部原始失败分母）：
  - **`Fast2D` 默认测量模式**（独立接口 `-Fast2D` / `--fast-2d`，面向指定 2D 评测页面）：页面加载改善 **+44.83%**，首帧改善 **+27.23%**。
  - **`standard` 通用兼容模式**（不带参数直接启动）：通过启动阶段有界状态轮询替代固定等待，首帧点估改善 **+23.345%**（配对 95% CI `[22.406%, 24.363%]`），页面加载改善 **+12.036%**，renderer 创建 **+2.642%**；峰值 PSS 约 **425 MB**，整客机内存峰值 **~1.14 GB**（`< 1.5 GB`）。
- **社区贡献与可观测性**：上游 3 个 PR 已合入 x-kernel 主线（`!1039`、`!1050`、`!1059`）；提供崩溃上下文、卡顿诊断与 V8 内存泄漏三类可复用诊断工具链。

## 快速开始

完整 QEMU 运行环境使用独立的 T26 Watchdog Off v2 运行包。源码目录下的命令需要在相应位置提供客机镜像和当前内核，参见[交付说明](submission/README.md)。

Windows PowerShell（需 Python 3.11+、Pillow 与 `qemu-system-aarch64`）：

```powershell
# 默认测量模式（单独接口 -Fast2D，面向指定 2D 评测页面）
powershell -NoProfile -ExecutionPolicy Bypass -File submission/local-finals-t23/run.ps1 -Fast2D -CheckOnly
powershell -NoProfile -ExecutionPolicy Bypass -File submission/local-finals-t23/run.ps1 -Fast2D

# 通用兼容模式（standard）
powershell -NoProfile -ExecutionPolicy Bypass -File submission/local-finals-t23/run.ps1 -CheckOnly
powershell -NoProfile -ExecutionPolicy Bypass -File submission/local-finals-t23/run.ps1
```

Linux / ARM64 KVM 与 x86_64 WSL2 TCG（详看 [docs/t23-linux-kvm.md](docs/t23-linux-kvm.md)）：

```bash
# ARM64 KVM 目标机（默认测量模式，单独接口 --fast-2d）
python3 -B submission/local-finals-t23/host/t23_linux_host.py --accel kvm --fast-2d --check-only
python3 -B submission/local-finals-t23/host/t23_linux_host.py --accel kvm --fast-2d

# ARM64 KVM 通用兼容模式（standard）
python3 -B submission/local-finals-t23/host/t23_linux_host.py --accel kvm --check-only
python3 -B submission/local-finals-t23/host/t23_linux_host.py --accel kvm

# x86_64 WSL2 TCG 复现
python3 -B submission/local-finals-t23/host/t23_linux_host.py --accel tcg --gic-version 2 --fast-2d --check-only
```

### ARM64 Linux 一键拉起 QEMU 与性能测试

在目标机的 `XKernel-T26-Finals` 解压目录执行。启动器在界面或跑分进程启动前读取自身允许使用的 CPU，优先选择容量更高的物理核心。容量数据缺失时用标称最高频率比较，同一优先级按 CPU 编号排序。缺少 `taskset` 或允许使用的 CPU 数不超过 vCPU 数时，沿用当前亲和性。

图形启动器的「绑核」按钮在启动按钮旁。Fast2D KVM 完整跑分默认开启，Niri 与 Standard 可按需开启。使用 `--pin-cpu` 显式启用，或用 `--no-pin-cpu` 关闭。可将 `--run-cli` 换成 `--dry-run` 预览目标机选出的 CPU。

启动器在执行以下两条一键命令前共用这段实现。

```python
import os
from pathlib import Path
import shutil


def cpu_affinity_prefix(vcpus):
    """Choose vcpus host CPUs from the launcher's current affinity mask."""
    taskset = shutil.which("taskset")
    cpu_root = Path("/sys/devices/system/cpu")
    try:
        allowed = sorted(os.sched_getaffinity(0))
    except (AttributeError, OSError):
        return []
    if not taskset or len(allowed) <= vcpus:
        return []

    def cpu_attribute(cpu, name):
        try:
            return (cpu_root / f"cpu{cpu}" / name).read_text().strip()
        except OSError:
            return ""

    for metric in ("cpu_capacity", "cpufreq/cpuinfo_max_freq"):
        values = {cpu: cpu_attribute(cpu, metric) for cpu in allowed}
        if all(value.isdecimal() for value in values.values()):
            allowed.sort(key=lambda cpu: (-int(values[cpu]), cpu))
            break

    cores = {}
    siblings = []
    for cpu in allowed:
        core = cpu_attribute(cpu, "topology/thread_siblings_list") or str(cpu)
        if core in cores:
            siblings.append(cpu)
        else:
            cores[core] = cpu
    selected = sorted((list(cores.values()) + siblings)[:vcpus])
    return [taskset, "-c", ",".join(map(str, selected))]
```

```bash
# 在一键拉起 QEMU 界面之前自动检测并绑定宿主 CPU
./start-launcher.sh --run-cli --mode niri --pin-cpu
```

```bash
# 在一键性能测试之前自动检测并绑定宿主 CPU
./start-launcher.sh --run-cli --mode t25 --t25-mode fast2d --t25-accel kvm --pin-cpu
```

#### 宿主 GPU 档位

Niri 的「宿主 GPU 档位」默认是「系统默认」。选择「性能」后，启动器在 QEMU 打开显卡时识别对应设备，并临时切到驱动支持的性能策略，沿用系统原有的频率上下限。退出时恢复启动前的策略。运行日志显示检测结果和实测频率。缺少调频接口或写权限时，演示仍按系统策略启动。

```bash
# 一键拉起 QEMU 界面，并启用自动绑核和宿主 GPU 性能档
./start-launcher.sh --run-cli --mode niri --pin-cpu --gpu-mode performance
```

## 文档导航

- 技术概论：[OVERVIEW-20261111.md](OVERVIEW-20261111.md)
- 构建说明：[docs/building.md](docs/building.md)
- 性能指标：[docs/t23-current-numbers.md](docs/t23-current-numbers.md) · [docs/performance.md](docs/performance.md)
- 运行与验收：[docs/verification.md](docs/verification.md) · [tests/USAGE.md](tests/USAGE.md)
- 上游贡献：[docs/upstream.md](docs/upstream.md)
- 历史证据：[evidence/README.md](evidence/README.md)

## 许可

[Apache-2.0](LICENSE)。第三方组件与声明见 [NOTICE](NOTICE) 与 [kernel/LICENSE](kernel/LICENSE)。

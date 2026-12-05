# T23 Apple Silicon 启动器

此入口用于在 Apple Silicon 的 macOS 上复验同一个 T23 交付包。默认使用 QEMU HVF，完整试次复用 T23 的指定页、renderer、截图、PSS、R55 内存和关机验收。启动器已做离线检查，Apple Silicon 实机验收待完成。

## 准备

使用 Apple Silicon 原生 Python 3.11 或更新版，以及带 HVF 的 `qemu-system-aarch64`。QEMU 的实际加速器查询需要 **10.2 或更新版**。终端中 `uname -m` 应为 `arm64`。若使用 Homebrew，可用 `brew install qemu` 安装 QEMU。 [QEMU 安装说明](https://www.qemu.org/download/) · [QMP 加速器接口](https://www.qemu.org/docs/master/interop/qemu-qmp-ref.html#command-query-accelerators)

把启动器解压后，复制收件人第二版的完整 `local-finals-t23/` 目录到启动器旁边。该目录在分发件的 `recipient-r2/unpacked/complete/local-finals-t23/`，内含 `disk.img`、`manifest.json` 和 `host/t23_linux_host.py`。也可用 `--package "/完整路径/local-finals-t23"` 指定已解包的位置。启动器使用临时快照盘，结果默认另写到 `~/t23-mac-results/`。

```sh
python3 -m venv .venv
.venv/bin/python -m pip install Pillow
.venv/bin/python -B t23_macos_host.py --check-only
```

`--check-only` 核验包清单和运行资产，创建暂停的空虚拟机，确认 QMP 所见的实际加速器，并正常关闭。预检报告和 QEMU 日志保存在结果目录。HVF 失败时此次预检结束。需要做软件模拟对照时单独指定 `--accel tcg`。

## 完整验收

预检通过后先跑默认模式，再跑 Fast2D。每条命令启动一场，产生独立试次目录。

```sh
.venv/bin/python -B t23_macos_host.py
.venv/bin/python -B t23_macos_host.py --fast-2d
```

默认虚拟机为 `virt,gic-version=3`、4 vCPU 和 4 GiB。QEMU 若报告 GIC 配置不兼容，可用 `--gic-version 2` 重新预检，另留试次目录。同机对比时，两组使用同一 QEMU、GIC 与加速器。

将完整的 `t23-mac-*` 结果目录带回。关键文件包括 `preflight.json`、`acceptance.json`，以及试次下的串口、内存样本、QEMU 参数、截图和关机记录。若失败，优先带回 `qemu-probe.log` 或 `runner.log` 和实际已生成的试次目录。Mac 结果以 Apple Silicon／HVF 单独报告，统一平台资格和名次按 D3000M／银河麒麟实测处理。

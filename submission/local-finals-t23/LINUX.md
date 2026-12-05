# T25 Linux 运行说明

ARM64 KVM 需要可执行的 `qemu-system-aarch64`、可读写的 `/dev/kvm`、Python 3.8 或以上以及 Pillow（实跑截图校验）。目标 Kylin 主机的 QEMU 版本为 11.1.3。Linux 入口先启动暂停的快照探针，通过 QMP 确认请求的加速器，再校验运行资源。完整验收记录写入输出目录的 `preflight.json` 与 `acceptance.json`。

```sh
sh run.sh --accel kvm --fast-2d --check-only
sh run.sh --accel kvm --fast-2d --out ../runs/kvm-fast2d
sh run.sh --accel kvm --check-only
sh run.sh --accel kvm --out ../runs/kvm-standard
```

x86_64 Linux / WSL2 可选 TCG 与 GICv2。

```sh
sh run.sh --accel tcg --gic-version 2 --fast-2d --check-only
sh run.sh --accel tcg --gic-version 2 --fast-2d
```

见 [运行包说明](README.md) 和 [实测证据索引](evidence/README.md)。

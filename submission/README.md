# T26 正式交付

当前发布版本为 **T26 Watchdog Off v2**。源码、机制说明与验收记录在 [local-finals-t23](local-finals-t23/README.md)。这是历史运行目录名，实际使用 T26 内核。

| 文件 | SHA-256 |
| --- | --- |
| `kernel/xk-t26-crashpad.bin` | `7fd6cd1d0525626721d08ea50384cde3636b4e2d69ecb865d46c99a2eb568146` |
| `pages/index.html` | `831cf28f3748940b450d1da325aa39a2dcaea2fee15b0532bf4111144d176b38` |

## 运行包

[GitHub Releases 正式下载](https://github.com/xitoulaoxi-oss/x-kernel-chromium/releases/tag/t26-watchdog-off-v2) · [跑分包](https://github.com/xitoulaoxi-oss/x-kernel-chromium/releases/download/t26-watchdog-off-v2/t26-watchdog-off-v2-kvm.tar.gz) · [完整运行版下载脚本](https://github.com/xitoulaoxi-oss/x-kernel-chromium/releases/download/t26-watchdog-off-v2/download-t26-release.sh)。

解压 `XKernel-T26-Finals-20261201-Watchdog-Off-v2.zip`，在解压目录校验并启动。该包自带客机镜像、内核和 QEMU，ARM64 KVM 宿主须能访问 `/dev/kvm`。

```sh
sha256sum --quiet -c SHA256SUMS
./start-launcher.sh --tab t25
```

在图形启动器选 KVM 后，可运行预检、Fast2D 或 Standard。启动器的桌面入口可运行 Niri。商店独立入口为 `./start-store.sh`。

## 源码与验收

- [内核补丁与构建基线](../patches/README.md)
- [正式跑分七轮验收](local-finals-t23/evidence/t26-watchdog-off-v2/comparison.json)
- [Linux 和 TCG 运行选项](local-finals-t23/LINUX.md)

运行包内的 `finals-t25` 对应仓库的 `local-finals-t23`。要从源码目录运行验收，可按 [manifest.json](local-finals-t23/manifest.json) 将正式运行包内的 `disk.img` 和 `kernel/xk-t26-crashpad.bin` 放回对应路径。

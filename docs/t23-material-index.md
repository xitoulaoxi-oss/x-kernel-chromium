# T23 提交材料与目录索引

本文档提供本仓库技术文档、交付运行包、外置大文件与验证工具的集中索引。

## 核心文档与入口

| 材料 | 路径 |
| --- | --- |
| 仓库根目录总览 | [README.md](../README.md) |
| 项目技术概论与演进汇总 | [OVERVIEW-20261111.md](../OVERVIEW-20261111.md) |
| 性能与稳定性数据汇总 | [docs/t23-current-numbers.md](t23-current-numbers.md) |
| 当前正式运行包说明 | [submission/local-finals-t23/README.md](../submission/local-finals-t23/README.md) |
| Linux / ARM64 KVM 使用指南 | [docs/t23-linux-kvm.md](t23-linux-kvm.md) |
| 构建说明 | [docs/building.md](building.md) |
| 性能测量口径 | [docs/performance.md](performance.md) |
| 测试与验收说明 | [docs/verification.md](verification.md) · [tests/USAGE.md](../tests/USAGE.md) |
| 上游 PR 贡献说明 | [docs/upstream.md](upstream.md) |
| renderer / PSS / WebGL 说明 | [docs/t23-renderer-memory-webgl.md](t23-renderer-memory-webgl.md) |
| 故障诊断指南与 CDP 取证 | [docs/t23-crash-and-first-key.md](t23-crash-and-first-key.md) |
| 视频缩放独立原型 | [demo/video-scale/README.md](../demo/video-scale/README.md) |

## 运行包内容（`submission/local-finals-t23/`）

| 路径 | 用途 |
| --- | --- |
| `kernel/xk-pss-slice-12.bin` | 发布内核二进制（带 epoll 恢复注册修复与可开关 PSS/trace 支持） |
| `disk.img` | 2 GiB 客机工作盘（只读快照模式运行） |
| `pages/index.html` | 指定评测 HTML 页面 |
| `build/`、`guest/` | 启动链脚本（含 `standard/` 覆盖件与共享 `Fast2D` 脚本）与静态 CDP 探针 `xkcdp36` |
| `host/` | 模式分发器 `mode_staging.py`、Linux 入口 `t23_linux_host.py`、PSS/QMP/R55 门校验器 |
| `run.ps1` / `run.sh` | Windows / Linux 一键检查与启动入口 |
| `manifest.json` | 全量运行资产与证据 SHA-256 清单 |

## 外置资产清单

源码包不包含 2 GiB 磁盘镜像与超大调试符号，完整分发时按下列资产核对 SHA-256：

| 资产 | 字节 | SHA-256 | 存放位置 |
| --- | ---: | --- | --- |
| 客机工作盘 `t23_disk` | 2,147,483,648 | `6db09c980c34158b236a1b63979e911207a1e59b3b76125439d4b8e831d6db8a` | `local-finals-t23/disk.img` |
| 功能演示录屏 `T23-default-F2.mp4` | 697,054 | `0abfd80757956e830eedbf7b7c47f91a294127042805473f1df513cf35220932` | `external-assets/T23-default-F2.mp4` |
| Chromium 调试符号 `chromium.debug` | 171,789,304 | `ad05dc5ffcaf3b95851f711f7461b58158cd84937baf3dca43fe945c5ae33071` | `external-assets/chromium.debug` |
| Chromium 调试包 `chromium-dbg-142.0.7444.59-r0.apk` | 27,628,740 | `eb01c71266cb173b5c098229e5bebff3a92c591ccb20f51c0115674baf9b4814` | `external-assets/chromium-dbg-142.0.7444.59-r0.apk` |

# x-kernel Chromium Runtime

在 AArch64 QEMU（纯 TCG）上运行 x-kernel、Xorg、JWM 与 Chromium 的完整运行时与性能工程仓库。

本仓库包含：x-kernel 内核源码与构建切片、客机/宿主观测工具链、官方测试页、T22 交付包（**永久回退基准**）及其实测证据摘要。

- 项目概论与得分点拆解：[OVERVIEW-20261111.md](OVERVIEW-20261111.md)
- 构建说明：[docs/building.md](docs/building.md)
- 性能口径与限制：[docs/performance.md](docs/performance.md)
- 运行与验收：[tests/USAGE.md](tests/USAGE.md)
- 历史验证证据：[evidence/README.md](evidence/README.md)

## 当前状态（2026-11-14）

| 项 | 状态 |
|---|---|
| 功能链路 | X11 + JWM + Chromium 在 QEMU 内启动并加载官方页；窗口、输入、CDP 取证可用 |
| 永久回退基准 | `submission/local-finals-t22`（2026-11-13 起，`PERMANENT_BASELINE`） |
| T22 验收 | 严格合格线 6/6 PASS；见 `submission/local-finals-t22/T22-ACCEPTANCE.json` |
| T22 vs T20（同机 5+5 交错） | 首帧 **+13.41%**、页面 **+6.62%**、renderer **+5.66%**、首绘 **+7.02%**、PSS 持平 |
| 冷启动稳定性 | **未闭合**：20 次冷启动仅 10 次取得完整样本，启动停滞根因仍在定位 |
| 官方 before/after | T22 上未重测；不宣称官方得分、名次、资格线或 15% 档 |

性能数字只代表上述批次的本机实测，不构成对评测环境的承诺。失败场次全部保留在证据中，未做替换或补场。

## T22 交付包（永久回退基准）

`submission/local-finals-t22/` 由 T20 完整复制而来，**唯一代码改动**是
`build/20261111/renderer/xk-main43.sh`：把同步的 net 预热改为后台并行
（`x1-input` 前移 + `&` + `wait`），使字体/Chromium 页缓存预热与 Xorg/JWM 启动重叠。
逐行差异见 `submission/local-finals-t22/T22-DRIVER-DIFF.txt`。

| 资产 | 路径 | SHA-256 |
|---|---|---|
| 内核切片 | `submission/local-finals-t22/kernel/xk-pss-slice-12.bin` | `8e40daac8abb50cdfc50060ac0a7cf77b97cced3f17b4b4fdb320de88e4afe27` |
| 官方页 | `submission/local-finals-t22/pages/index.html` | `831cf28f3748940b450d1da325aa39a2dcaea2fee15b0532bf4111144d176b38` |
| 交付清单 | `submission/local-finals-t22/manifest.json` | 见文件内逐项哈希 |

> **客机磁盘镜像（`disk.img`，2 GiB）不随仓库分发**，由赛题方提供；运行时通过 `-Disk <image-path>` 指定。
> `measure/`、`evidence/`、`media/`、`diagnostics/` 为本地运行产物与截图/录像，同样不进入仓库。

T20 包保留为历史基准与回退目标（manifest 哈希 `9be08aa7…adca838c` 未变）；评测指向 T22 即使用并行预热版本，指回 T20 即回到基准。

## 目录

| 路径 | 用途 |
|---|---|
| `kernel/` | x-kernel 完整源码（Rust）、平台支持与许可证 |
| `build/` | 内核构建切片与 T22/T20 启动链脚本（`build/20261111/renderer/`） |
| `host/`、`guest/` | 宿主验收/观测工具，客机配置与探针 |
| `tests/`、`pages/` | 回归用例、一键入口、官方测试页 |
| `submission/local-finals-t22/` | **永久回退基准**：启动链、内核、页面、清单与验收 |
| `patches/`、`rootfs/` | 上游补丁与镜像配置 |
| `docs/` | 架构、构建、性能、可观测性与限制说明 |
| `evidence/` | 精简验收证据、失败样本与来源哈希 |

## 快速开始

依赖：Windows PowerShell 5.1、Python 3.11+、QEMU 8.0+（AArch64，纯 TCG，禁用 KVM/HVF）。

```powershell
# 功能与加载验收（镜像路径由赛题方提供）
powershell -NoProfile -ExecutionPolicy Bypass -File tests/run-finals.ps1 -Mode preflight -Disk "<image-path>" -Kernel submission/local-finals-t22/kernel/xk-pss-slice-12.bin
powershell -NoProfile -ExecutionPolicy Bypass -File tests/run-finals.ps1 -Mode smoke -Disk "<image-path>"
powershell -NoProfile -ExecutionPolicy Bypass -File tests/run-finals.ps1 -Mode load -Disk "<image-path>"
```

```bash
# WSL2 Ubuntu：从源码构建内核
bash build/build-kernel.sh
```

T22 交付包自带启动器与验收脚本：

```powershell
cd submission/local-finals-t22
powershell -NoProfile -ExecutionPolicy Bypass -File run.ps1
python final_acceptance_t22.py
```

DOM 取证在 QEMU snapshot 内按需开启客机 CDP 并记录策略变化；禁止在可写原镜像模式使用该调整。窗口色数只作辅助判据，页面 URL、完成状态与实际检查结果必须同时满足。失败返回非零并保留日志。

## 边界

1. 不声称官方得分、资格线、名次、15% 档或现场结论。
2. 不声称冷启动已稳定；启动停滞根因未闭合。
3. `renderer_from_chromium_s` 为宿主观察口径（`W1 started` → nonce 匹配 `XK_RENDERER_READY`），不可与早期工具链的绝对值直接比较。
4. 性能中位数只在完整准入样本上计算，失败率以全部尝试为分母，二者分栏报告。
5. 上游贡献见 [docs/upstream.md](docs/upstream.md)。

## 许可

[Apache-2.0](LICENSE)。第三方来源与声明见 [NOTICE](NOTICE) 与 [kernel/LICENSE](kernel/LICENSE)。

# T23 分发件与 2D 显示统计独立验收

2026-11-23（香港时间）。**分发内容与解包后的运行证据通过。收件人说明的一键验收命令需要修正后再冻结文档归档。** 复核对象为 `submission` 下与 `for github` 同级的 `release-20261123/`，复核使用现有原件。

## 分发与解包

- 流式验证四个 ZIP 的大小、SHA-256、成员集合及逐成员内容。解包目录 **4,482** 个实体文件，逐项大小及散列全部匹配，其中源码树 **4,445** 个文件。完整 ZIP 的两个分卷独立验明，拼接字节流 SHA-256 为 `96b392ab2182c5180eed58a2839c3cb33d04c094f30815a2181629cbcd438d01`，各分卷均小于 2 GiB。
- 两个解包树的 T23 manifest 均为 `ff224150e2a490b4f9531e77174bb822514ebb0c8ad6ef42861b072b37925448`，**20 个运行文件、7 项证据**逐项相符，与前次独立候选一致。`disk.img` 仅在 `unpacked/complete/local-finals-t23`，原始 SHA-256 `6db09c98…` 匹配。
- 从解包源码树的脚本向完整包传入绝对路径，一键验收复跑 **5/5**，覆盖 **14 份文档、286 条引用，0 缺失、0 越界**。现有 `unpacked/README.md` 的 `--dir complete/local-finals-t23` 会被验收脚本解析到 `source-tree/complete/local-finals-t23`。在解包根照抄实跑为 `NOT ACCEPTED`，改用下面命令实跑恢复 **5/5**。冻结文档归档需同步修正。 [前次验收](t23-delivery-independent-review-20261123.md)

```powershell
$package = (Resolve-Path -LiteralPath 'complete/local-finals-t23').Path
python -B source-tree/tests/final_acceptance.py --dir "$package"
```

## 解包运行原件

从该次 Windows、WSL、Fast2D 三场的样本、串口、PSS、R55、QMP 和暂存驱动重算，三场均有效且模式匹配。Windows 和 Fast2D 的 QEMU 命令指向解包完整包的工作盘。WSL 记录 TCG/GICv2 和 `query-kvm.enabled=false`。

| 模式 | 首帧 | 页面 | renderer 完成确认 | 峰值 PSS | QMP 退出 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Windows TCG standard | 58.063 s | 15,365.9 ms | 144.381 s | 425,498 kB | 0.219 s |
| WSL2 TCG/GICv2 standard | 95.907 s | 35,238.9 ms | 159.936 s | 395,434 kB | 0.035 s |
| Windows TCG Fast2D | 52.272 s | 10,246.5 ms | 142.757 s | 424,419 kB | 0.172 s |

各行是一场启动验收。运行文件和证据条目与原候选逐字节一致，Fast2D F2/F4 与默认 `run.ps1` 20 场按其原批引用。正式 `coldstart20.py` 仍为 `NOT_RUN`，统一平台与 ARM64 KVM 暂未采证。现有正式 T23 manifest 仍为 `2e0ec38f…`，默认 `standard`，QEMU 现态为 0。

## 显示命令与跨层回放

- `delivery-20261123/audit/p2-trace/trace.log` 共 **2,001** 条事件，依次为 `TRANSFER_TO_HOST_2D`、`SET_SCANOUT`、`RESOURCE_FLUSH` 的 **667** 组三元序列。全部 `SET_SCANOUT` 都指定 scanout 0、resource `0x1001`、1280×800、起点 `(0,0)`，首次后相邻重复 **666** 次。
- 整份 trace 只有事件与参数，无导航边界、时间戳和命令完成记录。报告的计数适用于这一次诊断启动的全段日志。`run2.log` 保留了 PASS 文本，所指向的 `diag/p2-trace/run2` 独立验收原件未在本次验收目录找到。故本轮只确认原始计数，负载分段、现场资产身份和时延由下一轮同场保存。
- `delivery-20261123/audit/P2-2.md` 已有跨时钟对齐方案，演示代码和现场试次仍待实现。 [下一步任务书](tasks/t23-release-switch-and-display-20261123.md)

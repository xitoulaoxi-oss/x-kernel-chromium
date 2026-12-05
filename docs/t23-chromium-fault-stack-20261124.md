# T23 Chromium 故障线程取证验收

2026-11-24。诊断内核基于已验明的 T23 构建树，沿用发布配置。内核 SHA-256 为 `dd95f5f6a6d53a01d1a4bc24276064fa1e6c1a1da5a227b13092a73300a952cc`。单个隔离补丁只在指定浏览器程序或受控探针的用户态故障分支中记录线程身份、寄存器和有界帧记录。QEMU 使用快照盘。正式 T23 和实验母本清单、内核、盘和指定页已复核，QEMU 终态为 0。

| 步骤 | 结果 | 证据边界 |
|---|---|---|
| P0 正常与受控冒烟 | **2/2 PASS**，两场 R55 最大间隔均为 **2 秒** | 受控程序确实经过新增内核故障采集，保存故障线程 PC、SP、FP、LR 和栈帧记录 |
| 受控栈独立复算 | **4 帧**，`controlled_leaf → controlled_middle → controlled_outer → main` | 用同场 PID、TID、启动时标、故障地址和对应 ELF 复核，另检查身份不符、坏帧、错模块和栈不可读四个离线反例 |
| P1 Chromium 自然故障观察 | **6/6 PASS**，六场均取得同一浏览器的早晚映射 | 串口复核未观察到自然故障，记 `NO_NATURAL_FAULT_OBSERVED`，真实栈待取 |
| P2 minidump | `MINIDUMP_BLOCKED` | T23 发布内核此前同场实测 `ptrace` 返回 `ENOSYS`，本轮采用定长栈帧记录，尚无可读 minidump 原件 |

受控故障通过说明采集器可在清理前留下上下文。实际 Chromium 栈的覆盖还取决于故障线程、有效帧链和同场模块映射。历史故障仍以指令地址和条件符号线索归档。

原始批次位于 `D:\x-kernel-dsh-bridge\submission\expriment-perf\runs\t23-chromium-fault-stack-20261124T034053Z`，包含诊断补丁、构建配置、实际 runner、全部串口、映射、启动验收和复算。

[独立复算](../runs/t23-chromium-fault-stack-20261124/INDEPENDENT-REVIEW.json) · [任务书](tasks/t23-chromium-fault-stack-20261124.md) · [历史符号化](../runs/t23-submission-20261125/P1-crash-symbolization.md)

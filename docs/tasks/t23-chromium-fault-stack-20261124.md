# T23 Chromium 同场崩溃取证任务书

交给 DSH 执行。目标是在冻结 T23 的前提下，取得真实 Chromium 故障的同场进程身份、故障线程上下文和可独立复算的符号栈。先完成诊断链，只有发现真实故障时才裁决实际定位能力。Crashpad minidump 单独判定。

## 1. 接手与冻结

| 用途 | 路径 |
|---|---|
| 实验母本 | `D:\x-kernel-dsh-bridge\submission\release-20261123\recipient-r2\unpacked\complete\local-finals-t23` |
| 正式 T23 | `D:\x-kernel-dsh-bridge\submission\for github\submission\local-finals-t23` |
| 已验证的轻量采集 | `D:\x-kernel-dsh-bridge\submission\expriment-perf\runs\t23-crash-same-run-20261124T032450Z-v2` |
| 新批次输出 | `D:\x-kernel-dsh-bridge\submission\expriment-perf\runs\t23-chromium-fault-stack-<UTC批次ID>` |

核对实验母本 manifest `ff224150e2a490b4f9531e77174bb822514ebb0c8ad6ef42861b072b37925448`、正式包 manifest `2e0ec38fd2cc251e3a60f6182a62d454ecf7a751db80abf424acc32527456cff`，以及内核、盘、指定页和既有 Chromium 调试符号。用隔离副本和 QEMU 快照，单 QEMU 串行。诊断内核或脚本单独构建和命名。许可范围为本机项目调试，保留正式入口、默认模式和现有证据，`merge_allowed=false`。 [历史取证与符号身份](../../runs/t23-submission-20261125/P1-crash-symbolization.md)

## 2. 已通过的起点

- 轻量版本按 Chromium 启动 PID 采集。单场原启动验收全过，R55 最大间隔 **2 秒**。浏览器 PID **152**、启动时标 **2283** 的早期和晚期可执行映射相同，两次均用匹配 Build ID 解析入口为 `_start`。采用此版本做续接，第一版全进程扫描曾遇到 R55 **3 秒**间隔，证据保留。
- 同场自发信号的受控独立程序取得了 PID/TID、PC、SP、FP、LR 和三个帧记录，配合同一 ELF 还原 **4 帧**。这个正例证明测试栈能独立复算。实际 Chromium 仍缺故障当时的线程数据。
- 同款 T23 发布内核实测 `ptrace(PTRACE_TRACEME)` 返回 **−1 / errno 38**，内核串口同场报告 syscall 未实现。目前 minidump 状态为 `NOT_PRODUCED`。两场都未观察到真实 Chromium 故障。

## 3. P0 让故障先于进程清理留下证据

1. 复用已验证的启动 PID 和进程启动时标检查。进程映射记录至少带本场 nonce、PID、启动时标、采样时刻、可执行文件身份及映射内容哈希。需要覆盖 renderer 时，先验证这类进程的身份和角色来源，再按已知对象增量采集。记录无法识别的角色或缺失映射。保留发布启动阶段和原 R55 门。
2. 评估最小故障时采集路径。优先复用已有故障日志与当前任务上下文。若需要隔离诊断构建，仅在已确认的用户态致命故障、进程尚未清理时保存本线程寄存器和有界栈片段。记录 PID、TID、启动时标、信号、故障地址、PC、SP、FP、LR、映射身份和有效范围。读不到时保存原因与已取得的字段。采集只适用于本批诊断对象。
3. 在两次固定冒烟中验证正常启动和受控已知调用链。受控用例应经过拟用于 Chromium 的同一故障采集通道，并能用交付的符号独立复算至少三个已知函数。将既有自发信号用例作为格式和展开回归。测试缺页、身份不匹配、错误模块和坏帧记录，确认工具会标记不完整。只保存崩溃后 QMP 的全核寄存器时，按快照时刻记录。

## 4. P1 固定窗口等真实 Chromium 故障

P0 通过后，在同一诊断配置中登记 **6 次**独立冷启动观察，逐场记录启动、指定页、renderer、PSS/R55 和 QMP。保留每场成败分母。由过去故障记录识别签名；正常运行、受控自测、等待超时和 Chromium 自然故障分开登记。

实际故障只接受同一场、同一 PID/TID 且身份可对账的记录。先用匹配 Build ID 与映射解析真实故障 PC，再从故障线程上下文展开。每帧写明符号、地址、所属模块和停止原因，可确定几帧就报告几帧。历史 `RefCountedBase::AddRefImpl()` 是基于异场映射的条件线索。结构化状态用 `NO_NATURAL_FAULT_OBSERVED`、`FAULT_WITHOUT_CONTEXT`、`FAULT_PC_SYMBOLIZED` 或 `FAULT_STACK_PARTIAL` 等实际结果。若整条栈可独立复算，记录验证覆盖和原件，不以固定帧数代替完整性判定。六场均未命中时交付可复用采集能力和分母，维持真实栈待证。

## 5. P2 独立裁决 minidump

现有 T23 身份与 `ENOSYS` 已验证，先开展兼容路径复核。若具备独立可用的客机调试支持或替代转储通道，用受控用例验证实际文件读回，核对进程、故障线程、异常、模块 Build ID、符号解析和原始哈希。若只有日志、寄存器或栈片段，分别按证据原有名称归档。可用前置仍缺时保留 `MINIDUMP_BLOCKED` 和具体原因。正式内核兼容性改动须单独立项和验收。

## 6. 交付与评分

输出 `PREFLIGHT.json`、实际 runner 散列、逐场账本、原始串口、同场映射、可展开的原始帧与复算结果、启动和 QMP 退出证据、冻结资产复核及 `REPORT.md`。同步 OVERVIEW 时分别写明受控栈、真实故障栈与 minidump 的状态。当前可声明真实故障的进程和指令地址已有证据、受控程序四帧可还原。真实 Chromium 符号栈和可读 minidump 等取得原件后再评估加分。 [本地评分规则](../../OVERVIEW-20261111.md#52-决赛评分满分-100统一平台现场评测)

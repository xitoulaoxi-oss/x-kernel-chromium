# T23 泄漏定位与崩溃取证续接任务书

2026-11-24。按 OVERVIEW §5.2 和 §7.87 执行。受控 Chromium 崩溃定位已有两场各 9 个栈位置。本轮优先交付可复算的内存泄漏定位证据，同时续接自然故障与标准 minidump。 [评分与项目状态](../../OVERVIEW-20261111.md) · [最新崩溃取证验收](../t23-chromium-minidump-validation-20261124.md)

## 1. 工作区和运行授权

| 对象 | 位置 |
|---|---|
| 正式 T23 | `D:/x-kernel-dsh-bridge/submission/for github/submission/local-finals-t23/` |
| 冻结实验母本 | `D:/x-kernel-dsh-bridge/submission/release-20261123/recipient-r2/unpacked/complete/local-finals-t23/` |
| 最新转储与自然观察原件 | `D:/x-kernel-dsh-bridge/submission/expriment-perf/runs/t23-chromium-minidump-validation-20261124T135303Z/` |
| 同场故障上下文 | `D:/x-kernel-dsh-bridge/submission/expriment-perf/runs/t23-chromium-crash-evidence-closure-20261124T090550Z/p3-controlled/` |
| 新批次 | `D:/x-kernel-dsh-bridge/submission/expriment-perf/runs/t23-leak-location-and-crash-evidence-<UTC批次ID>/` |

**诊断和复跑总场次不限。** 执行者可自主修 runner、采集脚本、测试页和隔离诊断产物，批次结束后自行复盘和续跑。每窗预登记构建、负载、分母、预定时长或场数、采集门和验收条件。失败与无效试次留原件，修复后另开新批。正式包、默认入口和现有基线冻结，`merge_allowed=false`。沿用快照盘、同场身份和单 QEMU 串行。性能批次占用宿主时先做离线工作。

## 2. 优先补齐泄漏定位

### 2.1 验证能找到保留路径

1. 复用现有 `leak_probe.py` 的 CDP、V8 堆指标和回收检查。另接 Chromium 堆快照与可用的分配采样，先在同一个 renderer 内做一组小规模正负对照。快照必须收齐分块和结束回执，绑定本场 nonce、页面 target、renderer PID、启动时标和采样阶段。 [原观测通道](../20261111/diagnostics-guide.md#31-观测通道正例受控增长) · [现有探针](../../tests/leak_probe.py) · [CDP HeapProfiler](https://chromedevtools.github.io/devtools-protocol/tot/HeapProfiler/)
2. 在隔离测试页复现实际会遇到的保留缺陷，例如组件销毁后事件监听器仍持有闭包。正例和对照执行相同的挂载、卸载、分配与回收步骤，只改变清理逻辑。每轮在同一稳定阶段采样，从堆快照识别持续增长的对象群、保留路径，以及可取得的分配点。保留原始快照和源代码位置。
3. 释放引用或修正清理逻辑后复测。按预登记条件同时核对对象数量、保留大小和回收后的曲线。独立读取者从盲化编号的原件指出异常臂、具体对象或代码位置，并能说明为何配对对照会回落。至少保留一次独立复跑。

**通过条件。** 可复算地指出受控缺陷的对象群与保留路径，修正后现象消失或回到预登记范围，对照全程有效。将它记为 Chromium 下的受控泄漏定位正例，并单列它的适用范围。

### 2.2 追踪正常负载下的疑似泄漏

- 先读已知 PSS 双峰和缓存对账，选已有异常线索或可重复的长稳、重复导航、标签页开关负载。固定入口、页面和阶段。用每次完成的实际负载次数作横轴，记录同一进程身份的各轮 PSS、匿名页和文件映射构成、V8 堆、窗口及进程数。记录回收前后和重复负载停止后的样本。 [T23 内存口径](../t23-renderer-memory-webgl.md#pss-与整客机-r55)
- 堆对象持续保留时走快照和分配路径。增长若主要来自非 JS 进程、映射或缓存，按进程与内存类别缩小范围，再用该路径已有的诊断工具取证。按证据区分预热、缓存、进程构成变化、回收延迟和持续不可回收增长。R55 与峰值 PSS 保留为运行验收指标。
- **真实产品泄漏通过条件。** 正常负载中可重复出现清理后仍保留的增长，并从同一场原件定位到对象、保留路径或所有权路径。若提交修复，需另外保存相同负载的受控前后对照。仅定位进程或类别时记部分进展。未发现泄漏时记录正常观察窗范围和实际分母，受控正例独立列出。

## 3. 崩溃与自然故障取证

- 沿用两场受控 Chromium 各 9 个栈位置及同场退出证据。采集链改动涉及故障上下文时，再用隔离受控正例验证。 [受控栈验收](../t23-chromium-crash-evidence-closure-20261124.md)
- 自然窗继续使用已经验通的身份、映射与生命周期观察器。先补上轮点击命中、循环加载和观察器收尾缺项。输入窗要记录 QMP 点击命中目标、真实焦点和页面回显。每次循环加载绑定 Chromium 实际导航标识和该次完成事件，再计入成功。输入与循环分别验收，其他已验通的负载可继续登记观察。
- 观测到自然故障时立即保存同场串口、故障线程、映射、构建与调试 Build ID。独立复算故障 PC 和至少一个可验证调用者，报告实际帧数、停止点及按证据确认的退出类型。否则保留 `NO_NATURAL_FAULT_OBSERVED`、实际观察时间及有效分母。

## 4. 标准转储先做离线复验

- 用既有受控现场修复 930 B 原型剩余的结构问题。参照固定版本的 Breakpad 定义核对异常流固定字段、ARM64 context 的 CPSR 位置与实际尺寸、线程和异常两处 context 引用及内存描述符。未采集字段按标准表达缺失，随文件交付来源表。
- 先用已知有效样例和旧原型验证工具能区分正负例。采用能实际解码 ARM64 context 的独立读取器，保存具体版本、原始读回和同场对账结果。异常地址与寄存器 PC 分开复算。只有异常、线程、PC/SP/FP/LR 和模块均由标准读取器读出且同场匹配，才记标准格式通过。
- 原生 Crashpad 单列。沿用 `MINIDUMP_BLOCKED` 及已有 `ptrace` 实测证据，取得可独立读回的原生产物后更新。 [上一轮格式复核](../t23-chromium-minidump-validation-20261124.md) · [Breakpad ARM64 定义](https://raw.githubusercontent.com/google/breakpad/main/src/google_breakpad/common/minidump_cpu_arm64.h)

## 5. 交接和验收

交付预登记、逐窗账本、快照或转储原件、解析结果、对象或调用栈证据、独立复算、`STATUS.json` 与简明报告。分别裁决受控泄漏定位、正常负载泄漏定位、自然故障栈、标准 minidump 和原生 Crashpad。给出可用于答辩的观测证据及原件位置，按实际覆盖更新 OVERVIEW §7 和 §8。收尾核对冻结包、文档链接与 QEMU 终态。

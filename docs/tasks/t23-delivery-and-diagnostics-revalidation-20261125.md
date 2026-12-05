# T23 交付与诊断复验任务书

2026-11-25，香港时间。按 P0 → P1 → P2 → P3 执行。先恢复本地交付验收，再复验诊断能力。可用于材料的现成证据包括两场受控 Chromium 各 9 个栈位置、受控泄漏正负对照和已验证的输入短窗。 [项目总览](../../OVERVIEW-20261111.md#788-t23-泄漏定位与标准转储续接2026-11-25) · [上一轮任务书](t23-leak-location-and-crash-evidence-20261124.md)

## 工作区与运行规则

| 用途 | 路径 |
| --- | --- |
| 正式发布与文档 | `D:/x-kernel-dsh-bridge/submission/for github/` |
| 正式 T23 | `D:/x-kernel-dsh-bridge/submission/for github/submission/local-finals-t23/` |
| 冻结实验母本 | `D:/x-kernel-dsh-bridge/submission/release-20261123/recipient-r2/unpacked/complete/local-finals-t23/` |
| 上轮批次与 786 B 原件 | `D:/x-kernel-dsh-bridge/submission/expriment-perf/runs/t23-leak-location-and-crash-evidence-20261124T144859Z/` |
| 同场受控故障原件 | `D:/x-kernel-dsh-bridge/submission/expriment-perf/runs/t23-chromium-crash-evidence-closure-20261124T090550Z/p3-controlled/` |
| 新批次 | `D:/x-kernel-dsh-bridge/submission/expriment-perf/runs/t23-delivery-and-diagnostics-revalidation-<UTC批次ID>/` |

**诊断、修复和复跑总场次不限。** 执行者可自主修正实验脚本、读取器、测试页和隔离诊断产物，每批结束后复算并自行续接。每批预登记构建、工作负载、计划场数或时长、有效分母和验收条件，保留失败原件，修复后另开批次。优先离线重放。在线测试沿用快照盘和单 QEMU 串行，宿主已有测量任务时先推进离线项。开工及收尾核对冻结资产。正式 T23 和历史基线冻结，默认模式保留，`merge_allowed=false`，不提交、不上传。

## P0 恢复交付验收

1. 把 §7.88 和 §8 三处指向发布目录外的引用换成仓库内相对链接。新增一份简明验收摘要，列出可复算的结果、文件散列、原件索引与未闭合项。实验室绝对位置可写在摘要的路径表中，分发包引用须落在发布树内。
2. 在 §7.88 和 §8 将 786 B 文件裁决改为 `MINIDUMP_PARTIAL_READBACK`。保留 168 B 异常流、四个 ARM64 寄存器和原 16/16 检查实际覆盖范围，记录本轮复核发现的结构缺口。受控泄漏行补记 renderer 身份缺失及快照保留路径边界，60 秒输入结果按短窗统计。保留两场受控 9 帧证据和新版评分原有口径。
3. 从发布根执行 `python -B tests/check_delivery_links.py --dir submission/local-finals-t23 --docs OVERVIEW-20261111.md` 和 `python -B tests/final_acceptance.py --dir submission/local-finals-t23`。保存日志。**验收为链接 0 缺失、0 越出发布根，包验收 5/5。** 完成后即可交付文档与已验收的正式包，后续诊断单列。

## P1 复验派生 minidump

1. 在隔离目录用原受控现场重建，归档 930 B 和 786 B 两个旧样本。先校验本批原件、同一故障线程、进程映射和对应 ELF Build ID。新产物单独命名，记录已采集字段、规范允许的占位及缺失字段。
2. 按固定版本上游定义检查全部流。已知问题包括 ARM64 context 的两份描述均只有 **272 B**，现代 Breakpad 读取器要求完整 **912 B**；模块条目写成 **112 B**，规范为 **108 B**，名称指针由标准的条目内偏移 **20** 错写到 **24**。校验 **168 B** 异常流、线程和异常的 context 引用与有效范围、模块名及身份记录。同时核对系统信息长度、Linux 异常编码、模块装载基址和栈内存描述。按上游格式表达缺失寄存器和栈内存，来源表标明实采范围。 [Breakpad ARM64 布局](https://raw.githubusercontent.com/google/breakpad/main/src/google_breakpad/common/minidump_cpu_arm64.h) · [流与模块定义](https://raw.githubusercontent.com/google/breakpad/main/src/google_breakpad/common/minidump_format.h) · [Breakpad 读取器](https://raw.githubusercontent.com/google/breakpad/main/src/processor/minidump.cc#L1025)
3. 用固定版本的上游 Breakpad 或另一个可实际解码 ARM64 context 的独立读取器，先读已知有效的 ARM64 样例，再读新产物。保存版本、输入 SHA-256 和原始输出。独立读取器须从异常和线程 context 读出并匹配 PC、SP、FP、LR，同时核对异常线程、模块名和可验证的模块身份。将异常地址与寄存器 PC 分别对账。转储可读性和栈展开帧数单独记录。
4. 用独立判定器重放旧 930 B、旧 786 B，以及截短 context、错模块名称指针、错线程 context 引用、错寄存器或模块身份等单项负例。要求每类在相应检查失败。**新件读回与同场对账全部通过，方可恢复 `STANDARD_MINIDUMP_PASS`。** 如果现有上下文只能用于部分读回，记录仍缺的字段或工具能力；仅在必须新增同场数据时安排受控补采。
5. 原生 Crashpad 独立裁决。保留 `MINIDUMP_BLOCKED` 与 `ptrace` 旧证据。可在隔离分支调查兼容性；原生路径通过以实际产出可读转储并回对同场身份为准。

## P2 补齐泄漏定位证据

- **受控正例补 renderer 身份。** 重用三场 11 份快照校验分析器。采集器通过浏览器级 CDP 会话取得进程列表，再把测试 target 与 renderer 的实际 PID、客机启动时标做独立对账。用可验证的进程对应关系校验快照前后同一 renderer，单靠进程列表推测时记部分通过。保留 nonce、target、采样阶段、快照分块及收尾回执。
- **定位保留路径。** 用快照边类型和边名称追踪已标记的 payload 到具体所有者，区分 `sessions` 和监听器闭包。若要分别归因，使用一次只改变一处保留引用的对照。保持相同的分配、卸载和回收顺序，匿名化样本标签后复算。输出对象数量、保留大小和修正后的曲线，说明哪段关系由快照直接读出、哪段来自源码。上轮已确认约 **+1 MB/轮** 的增长和修正对照的持平。
- **正常负载补长窗。** 先复用已有长稳负载，待 P3 导航证据验通后可加入重复导航。按实际完成次数采集同进程 V8 堆、各角色 PSS、匿名页、文件映射和进程数，记录负载前、负载中及停止后的同口径样本。分别报告每窗时长、完成次数和采样缺口。只有正常负载的持续保留能重复并定位到具体对象或所有权链，才裁决为真实产品泄漏。未观察到持续增长时，按实际窗范围结案。

## P3 补导航证据与自然故障观察

1. 保留已验收的点击命中和唯一文本回显。为重复导航先做一轮小规模链路冒烟：使用确实会新建文档的目标，在发起前订阅事件，保存原始请求、响应、主 frame 的实际 `loaderId` 和同一 `frameId/loaderId` 的完成事件。每次只登记一个明确试次，分别统计发起、提交、完成和无效。将同文档导航与完整文档加载单列，观测不到浏览器身份的场次保留原件。 [CDP 导航](https://chromedevtools.github.io/devtools-protocol/tot/Page/#method-navigate) · [生命周期事件](https://chromedevtools.github.io/devtools-protocol/tot/Page/#event-lifecycleEvent)
2. 观察器先于浏览器驱动启动，逐窗保存心跳、同进程映射、退出类型及正常收尾。若自然故障发生，固化故障线程、寄存器、同场映射与 Build ID，独立复算 PC 和可验证的调用者，报告实际帧数。无故障窗保留 `NO_NATURAL_FAULT_OBSERVED`、时长及有效分母。窗口结束后可按新增负载或阶段继续登记；每轮都能独立交付现有结果。

## 收尾与交接

交付 `PLAN.json`、`STATUS.json`、逐窗账本、报告、读取器原始输出、独立验收和负例结果。分别记录交付包、受控泄漏、正常负载、自然故障、派生转储和原生 Crashpad 的状态。已明确的阻断项写明缺少的原件、工具或环境，继续处理其余项目。按实际裁决同步 OVERVIEW，并在最后重跑链接与包验收、复核冻结资产及本批 QEMU 退出。

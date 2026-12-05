# T23 standard 合入复验任务书 · Antigravity Orchestrator

2026-11-25。目标是把 `jwm-settle-2` 做成**可以提交合入裁决的 standard 候选包**。保住已测得的首帧收益和原有功能、内存资格线及 Fast2D 证据。先核对启动链身份，再做完整候选功能、长稳与交付文档验收。 [计分优先任务书](t23-score-priority-and-fixes-20261125.md) · [计分批执行原报告](../t23-score-priority-result-20261125.md)

## 1. Orchestrator 分工与执行权限

建议用 **Gemini 4 Neon High** 规划和复核，执行模型用 **Gemini 4 Hydrogen**。规划模型先读已有证据、锁定基线、制定顺序与验收条件。执行模型可以在隔离目录自主装配、改启动分流与测试工具、运行本批 QEMU、定位失败、修复后另开批次。每个阶段完成后由规划模型从实际暂存散列和原始记录重新裁决。遇到阻断先查清原因，并继续能独立推进的项目。

单 QEMU 串行，其他批次占用时做离线工作。先检查可用磁盘和当前任务，所有输出用新目录。诊断和修复总场次不限，正式性能比较各固定 **8+8**，失败保留并单列。正式包、历史基线和原始证据只读。保持 `merge_allowed=false`。正式目录切换、默认入口变更、提交、推送、上传等待明确批准。

## 2. 冻结资产与已验证事实

| 用途 | 位置与身份 |
| --- | --- |
| 正式 T23，standard 与 Fast2D 的回退母本 | `D:/x-kernel-dsh-bridge/submission/for github/submission/local-finals-t23`，manifest `2e0ec38fd2cc251e3a60f6182a62d454ecf7a751db80abf424acc32527456cff` |
| 已测 standard 候选 | `D:/x-kernel-dsh-bridge/submission/expriment-perf/runs/t23-overnight-global-20261125T011600Z/candidates/jwm-settle-2/package`，manifest `f35dba9fff2c5c766e85b4aea11a2e2005a1995123c2df3e3c224a724cefa69b` |
| D6-001 计分对照 | `D:/x-kernel-dsh-bridge/submission/D6-001/kernel/kernel-keepalive.bin` 与 `D:/x-kernel-dsh-bridge/delivered/agentos-disk.img`，全量散列见 [计分任务书](t23-score-priority-and-fixes-20261125.md) |
| 上轮原件 | `D:/x-kernel-dsh-bridge/submission/expriment-perf/runs/t23-score-priority-and-fixes-20261125T021500Z` |
| 新工作区 | `D:/x-kernel-dsh-bridge/submission/expriment-perf/runs/t23-standard-merge-revalidation-<UTC批次ID>` |

- **计分已证。** standard 对 D6-001 固定 8+8，7 个共同有效对，首帧点估计改善 **23.345%**，配对区间 **22.406%–24.363%**，本地 15% 档成立。D6 的超时保留。对正式 T23 的守分批有 7 个共同有效对，首帧逐对中位快 **10.483%**，页面慢 **0.623%**，PSS 增 **0.277%**。候选其中一场 PSS 采样不完整，保留 **7/8** 分母。
- **上一轮功能与长稳仍有身份缺口。** F2/F4 的 JWM 脚本确为候选的 `sleep 2`，两场 `x1-input.sh` 均用了旧固定等待。此次需要验收完整 standard 组合的实际启动链。
- **Fast2D 保持正式路径。** 同一候选的 Fast2D 页面中位回退 **+2.231%**，已有拒绝裁决。现有正式 Fast2D 成绩与功能完整性作为守分证据。 [夜跑摘要](../t23-overnight-global-20261125.md)

## 3. P0 先装配隔离的合入候选

1. 从正式 T23 复制一份完整隔离包，以现有 manifest 和两种模式的实际暂存文件为对照。磁盘用验证过的只读母本或隔离副本，运行用快照。核对资产与启动链之后生成 `PREFLIGHT.json`。
2. 复用已有模式参数分流，把 standard 独有覆盖限制在下表三处。旧公共文件继续供 Fast2D 取用。以逐场临时 staging 做选择，避免先启动 standard 后 Fast2D 继承前一次覆盖。重新生成隔离包 manifest，记录新增、变化与可回退的文件。现有可调用入口全部盘点，分别核对实际支持的 Windows 和其他平台入口。Windows TCG 结果单列。
   
   | standard 组件 | 已测候选 SHA-256 |
   | --- | --- |
   | `build/20261111/renderer/xk-main43.sh`，MEMSTART 有界就绪 | `18736283b23999bf532a8cfd7e69de788af735a6f5f510802e55cb48b3c4b8b0` |
   | `guest/x1-input.sh`，等待旧进程退出 | `e531cb1df6a2e09c4a2b16d08d14189fceaa9ab170562b83081a1eec85c61e60` |
   | `guest/y3-jwm-stock.sh`，JWM 固定等待 2 s | `7970d0e8b3fe39c9f44b1ba2ac634cee4aaf36d87713f65b9df2ff61c461e228` |

3. standard 与已测候选逐项核对实际暂存的完整内容。Fast2D 与正式原入口逐项核对，包含原 `x1`、原 `xk-main43`、原 JWM `sleep 5`、原 Fast2D Chromium 参数。验证 kernel、disk、page、QEMU 参数与 launch mode。只对明确的逐场变量（例如 nonce）做规则化比较，同时留原始散列。检查 standard→Fast2D 及反序两种方式。产出 `STAGED-IDENTITY.json`，有意差异逐项解释，其他差异先修复。
4. 两个模式从隔离包的正常入口各做自检和完整启动，正反顺序各覆盖。保存客机实际脚本散列或可对账的客机获取与执行证据、启动路径、功能与 QMP。隔离包不引入本次目标以外的候选差异。

## 4. P1 用完整 standard 组合验收 F2、F4 和体验

- **先修测试器选源。** F2/F4 必须从本次隔离包选择 standard 的 `x1-input.sh`、JWM 脚本和其余覆盖。优先接到与正常入口相同的选择逻辑。先离线重放旧 harness，确认能检出 `x1-input.sh` 误用。运行时保存客机获取、执行散列、MEMSTART/输入等待等实际标记。测试器若无法走完整生产启动链，保存分层结果并继续调整，直到能证明完整改动在被测会话生效。
- **F2 单会话**。指定页、多进程、两个可切换窗口、真实键盘输入与鼠标跳转、JS 与 CSS 按既有用例验收，须 **14/14**。保留失败与前置装配尝试。
- **F4**。沿用既有工作负载与 **30 分钟**窗口，要求 **10/10** 次成功加载、零崩溃、观察器和 QMP 正常收尾。确认实际运行的是完整候选路径。
- **滚轮、拖拽、视频**。沿用可在实际页面对账的旧负载，检查成功分母、方向、像素/可见响应、延迟和掉帧。照计分优先规则评估变化。新增功能失败、画质缩水、资格线失守或既有计分档确定下降，需要先修复。只要增分证据成立且已有得分守住，可接受指标变慢，记录幅度、尾部及现场名次风险。

## 5. P2 确认计分证据可沿用，Fast2D 继续守分

- **沿用已有 D6 计分批的条件**。P0 证明新隔离包 standard 的实际运行内容、加载路径和测量锚点与已测包一致，正常入口冒烟过线时，可引用上一轮 **23.345%** 与区间。若重装配改变任何影响计时的生效逻辑，用同口径重新登记 `D6-001 vs 新候选` 计分 **8+8**、`正式 standard vs 新候选` 守分 **8+8**。新批保留全分母，单独裁决。PSS 缺样原场保持测量无效。
- **Fast2D**。实际暂存字节、模式参数和启动行为对账一致且冒烟通过时，保留既有计分证据。如有实质改变，单独进行 Fast2D 8+8 与相应回归。资格线按原整客机峰值口径 ≤1.5G，PSS 独立报告。
- **现行评分**。更新隔离报告中的 `SCORE-DELTA-REVIEW.json`。按上次本地自评分的其他分项取值，standard 从严 **40.5 → 41/49**，点估计 **41/49** 保持。上游 9 分为待认定条件。现场名次 16、答辩与展示 35、统一平台资格另列。旧 56–58 留作历史版权重。

## 6. P3 恢复 OVERVIEW 与交付校验

1. 当前发布树 `OVERVIEW-20261111.md` 仅 360 行、止于 §7.22。先保留当前文件副本与 SHA-256，定位可验证的最近完整版本，检查本地快照、版本历史和原批次增量。已知实验副本 718 行、11 月 23 日分发源码副本 925 行，可以辅助对账。启动前重新核实是否已有其他会话恢复。
2. 在独立目录核对章节、评分和证据链接，逐条合并当前可确认的独有改动。恢复已核实的历史段落，有缺档时标注范围和原件来源。重点补齐新版 §5.2、§7.89–§7.92、§8 与材料索引。1430 B 派生转储保持部分读回，导航保持 21 个 loaderId 和实际 URL/readyState 证据，逐次完成事件待补。写明本轮候选与验收实际覆盖。
3. 在发布树形状一致的隔离目录跑文档链接检查和正式包验收工具，保存输出。用当前主文件散列复核并行修改，对账后提交 OVERVIEW 恢复候选与 diff。完整版本仍缺证据时写明缺段，继续完成候选验收。 [交付材料索引](../t23-material-index.md)

## 7. 裁决与交接

交付 `STATUS.json`、`STAGED-IDENTITY.json`、F2/F4 和体验原件、逐场账本、`SCORE-DELTA-REVIEW.json`、独立复算、OVERVIEW 恢复稿与差异、隔离包路径、manifest、切换与回退说明。收尾验证正式 T23 和基线散列，以及本批 QEMU 归零。

- **`READY_FOR_STANDARD_MERGE_REVIEW`**：完整 standard 候选通过启动、功能、长稳和体验，Fast2D 隔离证据齐全，已有得分守住，15% 档可复算，文档及交付检查通过。交给用户审阅。
- **`KEEP_ISOLATED` 或 `BLOCKED`**：指出具体缺项、已通过范围、下一项复验及是否有可独立保留的修复。保留原分母和可重建版本。
- 正式切换获明确批准后，用隔离包的相同资产和清单实施，切换前保存恢复点。切换后 standard 与 Fast2D 各做一次完整启动，核对实际 staged 路径和包验收。任何异常先记录并按已审阅的回退说明恢复。

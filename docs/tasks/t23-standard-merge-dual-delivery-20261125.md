# T23 standard 合入执行与双交付任务书 · Antigravity Orchestrator

2026-11-25，香港时间。首次提交须在 **2026-11-26 02:00 前**完成，之后可更新至 **2026-12-01**。今天先备好麒麟 D3000X 实机件，同时定向复验并争取将加速 standard 合入组委会预提交件。Fast2D 沿用已验收正式路径。在交付前保留可立即使用的稳定包。 [合入复验前置任务](t23-standard-merge-revalidation-20261125.md) · [计分证据](../t23-score-priority-result-20261125.md)

## 1. 分工、权限和冻结对象

Orchestrator 先核实工作区身份、试验顺序和剩余时间，再让执行模型做装配、试验、复算和打包。建议规划用 Neon High，执行用 Hydrogen。收到用户明确的本地切换授权后，达到本文条件即可执行本地合入、同步文档和出包。未满足条件时留候选并交付稳定包。Git 提交、推送及向实机接收者或组委会发送文件另由用户决定。

| 对象 | 当前已核对路径与身份 |
| --- | --- |
| 正式包、回退母本 | `D:/x-kernel-dsh-bridge/submission/for github/submission/local-finals-t23`，manifest `2e0ec38fd2cc251e3a60f6182a62d454ecf7a751db80abf424acc32527456cff` |
| 待合入隔离包 | `D:/x-kernel-dsh-bridge/submission/expriment-perf/runs/t23-standard-merge-revalidation-20261125T053540Z/isolated-package/local-finals-t23`，manifest `388dfc00a4546021f5de9f11438bfd05c0d33756d7a68d8a77a358d5d8ad6213` |
| 上轮验收、差异、回退手册及 OVERVIEW 恢复稿 | `D:/x-kernel-dsh-bridge/submission/expriment-perf/runs/t23-standard-merge-revalidation-20261125T053540Z/` |
| 麒麟实机稳定包 | `D:/x-kernel-dsh-bridge/submission/release-20261123/recipient-r2/unpacked/complete/local-finals-t23`，manifest `ff224150e2a490b4f9531e77174bb822514ebb0c8ad6ef42861b072b37925448` |
| 现成提交回退归档与收件人说明 | `D:/x-kernel-dsh-bridge/submission/release-20261123/archives/` 与 `D:/x-kernel-dsh-bridge/submission/release-20261123/recipient-r2/unpacked/README.md` |
| 今天的新工作区 | `D:/x-kernel-dsh-bridge/submission/expriment-perf/runs/t23-standard-merge-dual-delivery-<UTC批次ID>/` |

开工记下真实当前散列、Git 状态、剩余磁盘与 QEMU 进程身份。发现其他会话已经切换或恢复文档，先对比差异再续接。实验原件与稳定归档只读，盘使用快照，单 QEMU 串行，自有进程按 QMP 收尾。历史证据按原场次与版本保留。两份交付分别生成清单，记录 manifest 和实际交接的归档 SHA-256。

## 2. P0 先交付麒麟 D3000X 实机件

1. 直接使用已验收的 `recipient-r2` 完整运行包和收件人说明。包装、拷 USB 或分卷时保持原件及散列。确认收件方能取得 `disk.img`、`run.sh`、`host/t23_linux_host.py`、清单和 `LINUX.md`。发送给用户可核对的文件路径和对应散列。
2. 在收件机执行 `sh ./run.sh --accel kvm --check-only`，记录实际宿主架构、系统、QEMU 与 `query-kvm.enabled`。检查通过再各跑 standard 和 Fast2D 一场，保留实际 QEMU 参数、`acceptance.json`、截图、串口以及 QMP 关机记录。没有目标机或权限时，实机数据标待采。若只得到 TCG 结果，以 TCG 单列。
3. 实机回传单列版本及测量模式。先给对方可运行稳定包，后续如提供加速版 A/B 对照，另附新版包清单。两份包的耗时与得分证据各自对应实际版本。 [ARM64 Linux/KVM 说明](../t23-linux-kvm.md)

## 3. P1 短复验决定 standard 是否合入

已通过的事实为：隔离包双向启动 **4/4** 且 Fast2D 延续正式脚本，F2 **14/14**、F4 **1800.86 s、10/10 次加载、零崩溃**，完整候选启动机制已有散列和运行标记。尚待裁决的是第二个窗口位置的体验。原对照其中一对滚轮 P95 **+50.36 ms**、视频掉帧 **+2.82 个百分点**。点击和拖拽测试两臂都出现 2 px 定位偏差。

1. 复制上轮体验工具到本批目录，定位并修正窗口坐标补偿与校验口径。保存目标位置、实际窗口位置和点击点。先离线复验有偏差与正确命中的用例，A/B 使用同一份工具、窗口设计和阈值，变动限于取证工具。
2. 用正式 T23 standard 与 `388dfc00…` standard，在**原有疑点位置**预登记 **2+2**，同窗交错 AB/BA。核对 32 次打字、32 次滚轮、18 次点击、3 次拖拽和同样的 12 秒视频，保留失败与缺失。退出后复算时延、成功分母、掉帧、页面、PSS 和 R55。性能长测仍沿用固定 8+8 协议，本批定位体验。
3. **放行规则**。定位工具通过，功能成功数和画面未缩水，指定页、内存资格线、已有优化档和诊断均有证据守住，新增首帧得分依据有效，则支持本地合入。数据能解释的小幅回退可按计分优先接受，记录回退幅度、尾部和可能的现场名次影响。若观测无效、出现可归因的新功能失败、已取得档位下降，或复现实质回退但无法说明守分，留隔离并使用稳定预提交包。正式名次仍由统一平台实测。
4. 证据沿用以字节和调用链为准。若只修体验工具，完整候选的 F2/F4 可沿用。上轮 D6 8+8 对照首帧点估 **23.345%**，配对区间 **22.406%–24.363%**。standard 计时链与该批一致才沿用 **15% 档**，本地从严自评 **40.5 → 41/49**，点估计 **41/49**。若实际生效内容或关键计时路径改变，另起同口径计分和守分对照，各固定 8+8，30 分钟长稳按变动范围复验。

## 4. P2 通过后执行本地合入并复验

1. 先验正式包、候选、当前 OVERVIEW 与实际修改前 QEMU 终态。保留带 SHA-256 记录的回退点和精确差异，核对当前版本与上轮手册 `SWITCH-AND-ROLLBACK.md`。底层内核、盘、指定页继续使用已有散列。确保新路径不覆盖其他任务写入的同名文件。
2. 按已验收差异引入 standard 的 `xk-main43.sh`、`x1-input.sh`、`y3-jwm-stock.sh` 覆盖，新增 `host/mode_staging.py`，更新 `run_staging_vm.py` 和该正式包 manifest。Fast2D 的三个原脚本及 Chromium 参数逐项核对。只复制已核验的目标文件。
3. 用 `overview-recovery/OVERVIEW-20261111.restored.md`（上轮为 **1079 行**，SHA-256 `05052afc…`）作恢复底稿。与当前文件作对照，保留已发生的并行改动，写清此次采纳结果、模式、计分和回退。此前 1430 B 派生转储按**部分读回**、逐次导航完成事件待对账，受控栈与泄漏证据按实际保留。score 文档用现行 49 分本地口径，现场名次、答辩和资格单列。
4. 切换后从实际正式位置运行 standard 与 Fast2D 的 `-CheckOnly` 以及各一次**完整启动**。对照 guest 与 host 的真实暂存内容，查 Fast2D 无跨模式串扰，记录截图、renderer、内存、页面与 QMP。执行 `check_delivery_links.py` 和 `final_acceptance.py`，分别要求链接零缺失/越出、包验收 **5/5**。异常时按已保存的路径级回退点恢复全部本轮变更，复核原 manifest 和验收。

## 5. P3 组装预提交件并回读

- 从已经通过的正式组合生成**新的预提交目录和归档**。在预提交完整包内保留已验证的 Linux 入口 `run.sh`、`host/t23_linux_host.py` 和 `LINUX.md`，沿用同一份磁盘和页面。若借用 `recipient-r2` 的 Linux 入口或依赖，将其与合入版 runner 作为整体检验，单独生成归档用 manifest；正式树 manifest 与分发 manifest 分别登记。已验收的旧归档仍作为回退件。
- 从新解包目录核对运行文件加证据文件散列和文档链接。验证 Windows 与 WSL 的运行入口，至少做实际预提交包的 Linux 自检和完整启动冒烟，记实测是 TCG 还是 KVM。新 standard 有源文件说明，Fast2D 为原路径。按照实际接收要求附源码、完整包或分卷、清单、简短使用说明和性能对照证据。体积与上传回读依照接收渠道。
- 两份交付在 `SUBMISSION-INDEX.md` 列明用途、路径、版本、散列、平台、模式、有效性能证据和已知风险。旧版本与新版本可并存。若尚未到正式合入条件，预提交指向已验收稳定归档。候选和修复在首次提交之后继续，更新件另出清单与改动摘要，按 **12 月 1 日**最后修改期限安排。

## 6. 节奏、停止条件和交接

本地顺利时估计 **60–90 分钟**，实际压缩、Linux 回读与上传耗时以进度为准，上传另计。先冻结可交的稳定快照再开始复验。根据归档大小与实际传输速度倒推出安全封包点。接近截止且新件还未验收时立即交付稳定归档给用户，已经预登记的试验保留现有分母。

最终同步 `STATUS.json`、逐场账本、体验复算、切换前后清单、回退点、OVERVIEW 差异、双模式日志和 `SUBMISSION-INDEX.md`。两份归档交给用户，分别标识 **麒麟实测件** 与 **组委会预提交件**。如实区分本地合入已完成、实机成绩待采和外部提交回执待确认。

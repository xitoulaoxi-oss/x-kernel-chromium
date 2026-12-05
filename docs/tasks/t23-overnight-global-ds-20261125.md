# 给 DS 的 T23 夜间全局优化提示词

接手 T23 夜间全局优化。先读完整任务书 `D:/x-kernel-dsh-bridge/submission/for github/docs/tasks/t23-overnight-global-8x8-20261125.md` 和 `OVERVIEW-20261111.md` 的 §5.2、§7.84–§7.89、§8，查看昨晚的 `SUMMARY.md` 和 `BASELINES.json`，然后直接开工。用户另给时间时以其为准，默认次日上午 08:00 香港时间，开工写清绝对截止时间。

正式包在 `D:/x-kernel-dsh-bridge/submission/for github/submission/local-finals-t23`。原始冻结实验 A 在 `D:/x-kernel-dsh-bridge/submission/release-20261123/recipient-r2/unpacked/complete/local-finals-t23`。standard 与 Fast2D 目前共用昨晚的临时基线包 `D:/x-kernel-dsh-bridge/submission/expriment-perf/runs/t23-overnight-perf-20261123T150253Z/candidates/mem-input-ready/package`，按模式分别维护指针。扫描身份、磁盘、宿主负载，建立新的 `D:/x-kernel-dsh-bridge/submission/expriment-perf/runs/t23-overnight-global-<UTC批次ID>`。正式包、原始 A、历代临时基线与旧证据都只读，默认入口冻结。所有候选 `merge_allowed=false`，不提交、不推送、不上传。

自主选择有价值且能验收的工作。你可以改隔离副本的源码、内核、guest/host 启动链、采集器、读取器、测试、文档、兼容入口，交叉编译和运行本批 QEMU。除速度、内存和键鼠外，也可以补崩溃栈、派生转储、泄漏保留链、逐次导航、卡顿定位或一键运行。两场受控 Chromium 各 9 帧是已有正例，可用来复算和开发改进。补泄漏直接保留路径和 target 到 renderer 的证据可独立计为成果。可以实现新的可选接口，但要在本项目真实接入并通过对照。相同旧机制只在有新证据或针对旧失败的实质改动时重试。

先用任务书的旧实验及上游参考表去重。昨晚七组的 `main43-mem-ready`、各版 Xorg/JWM 轮询和 `mem-input-ready` 有结果，已有 Asterinas、Looking Glass、crosvm、Gfxstream、libkrun 等项目参考。已有结论直接引用。要找 GitHub 新方向，先明确调用方和缺口，随后记录版本、文件、许可证和借鉴点，再做可关闭、可回退的小候选。没有历史搜索记录就如实标明，查现有笔记再登记。

**每个正式候选、每个声称改善的模式，固定 8+8。** 运行时用同模式当前 A 与新 B 同窗交错，各 8 次独立冷启动，单 QEMU、关闭重追踪、失败不补。纯离线候选用 8 份不同的已登记原件或测试输入，两个工具各跑一次，分别保存正负例和结果。每组预登记主指标、场数、序列、成功条件和护栏；机制冒烟单列。验收后用原件独立复算，逐场保留失败与缺档。

主指标明显改善且守住护栏就保留可重建候选。只有证据支持在同模式至少一项明显更优，其余指标、尾部、失败率、功能和体验没有确认回退，而且可扩展性三项都过，才晋升为该模式的临时基线。功能或画质缩水、写死环境、依赖私有资产、关闭与回退不成立、需要维护两套同逻辑时，不能接力。两种模式分别裁决。晋升只改本轮指针，保存父版本，从新指针的隔离副本继续。无变化或负优化只留报告、账本和失败摘录。诊断或创新单项有价值时可以独立保留，无须和性能改动绑在一个基线。

每组完结后自动继续下一条有证据的工作，直到时间不足或有明确阻断，剩余时间做离线和归档。持续更新 `STATUS.json`。早晨输出当晚总表、候选位置、采纳的上游参考、基线链及散列、尚缺证据与可同步的 OVERVIEW 增量。复核冻结资产与本批 QEMU 终态。正式版的复验或合入由我另行决定。

[完整任务书](t23-overnight-global-8x8-20261125.md)

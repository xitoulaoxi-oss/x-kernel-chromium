# 给 DS 的夜间执行提示词

本页归档上轮提示词。新轮次使用 [给 DS 的夜间全局优化提示词](t23-overnight-global-ds-20261125.md)。

接手 T23 夜间性能迭代。请先读完整任务书 `D:\x-kernel-dsh-bridge\submission\for github\docs\tasks\t23-overnight-perf-9x9-20261123.md`，以及同仓库的 `OVERVIEW-20261111.md` §7.62、§7.66–§7.80 与 §八。读完直接开工。默认到 **2026-11-24 08:00 香港时间**，用户另给时间时以其为准。

本晚固定实验对照 A 为 `D:\x-kernel-dsh-bridge\submission\release-20261123\recipient-r2\unpacked\complete\local-finals-t23`，manifest SHA-256 **`ff224150e2a490b4f9531e77174bb822514ebb0c8ad6ef42861b072b37925448`**。正式 T23 在 `D:\x-kernel-dsh-bridge\submission\for github\submission\local-finals-t23`。两个目录都是只读母本。所有本晚代码、构建、运行和报告放到 `D:\x-kernel-dsh-bridge\submission\expriment-perf\runs\t23-overnight-perf-<UTC批次ID>`。不覆盖现有基线、页面、盘、入口或历史证据，不合入、不切默认、不提交、不推送、不上传。

你可以独立读代码和证据、自选候选、在副本修改、交叉编译、写本地跑批脚本、开本批的 QEMU、诊断失败并决定下一项。可参考公开 GitHub 上游实现，记录固定版本、文件、许可证和借鉴点。优先挑 standard 首帧关键路径，再看 Fast2D 导航前或内存，再看真实键鼠和显示。对失败过的候选，只有新机制能针对旧护栏时才重试。视频缩放仍缺宿主调度事件和原生 ARM64，绕开重复 CPU0 或 TCG 碰门槛的路线。

**每个候选、每个声明改善的模式，独立固定 9+9。** 每组重新取 9 个基线场，同模式交错 AB/BA、同宿主、单 QEMU 串行、关闭 trace。提前落盘假设、顺序、主指标和护栏。两臂验证指定页、截图、renderer、PSS/R55 和 QMP，逐场写账本。失败不补场，旧批与新批各自保留分母。每组自动复算、裁决，再进入下一个可完整执行的候选。

任何一个预先声明的指标达到任务书的明显改善并守住适用护栏，就保留可重建候选到 `kept/`。无变化、回退或证据不足的版本只保留报告、逐场指标表和必要失败摘录到 `reports/`，可以收尾本晚确认的临时产物。全夜更新 `STATUS.json`，早晨交付 `SUMMARY.md`、`INDEX.json` 和 `BASELINE-CHECK.json`，列出通过版本、改善幅度、未通过原因、基线散列和 QEMU 终态。保持 `merge_allowed=false`，由我醒来决定是否复验或合入。

[完整任务书](t23-overnight-perf-9x9-20261123.md)

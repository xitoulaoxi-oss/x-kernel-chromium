# T22 交付包（并行预热）

**来源**：完整复制 `submission/local-finals-t20/`，T20 原包与 manifest 哈希 `9be08aa7…adca838c` 分毫未动，可随时回退。
**状态**：`PERMANENT_BASELINE`（永久回退基准，2026-11-13 起）。严格合格线 6/6 PASS，且 T22 vs T20 同机交错 5+5 实测全面不劣于 T20。
**T20 保留为历史基准与回退目标**，其 manifest 哈希 `9be08aa7…adca838c` 始终未变。

## 唯一代码改动
`build/20261111/renderer/xk-main43.sh`：把同步的 net 预热改为后台并行（`x1-input` 前移 + `&` + `wait`），
使字体/Chromium 页缓存预热与 Xorg/jwm 启动重叠。详见 `T22-DRIVER-DIFF.txt`。
其余 117 个复制文件（含 `disk.img`、内核、官方页、采样器、历史证据）均保持原样。

## 证据
- 复测：`zcode-perf-lab/experiments/20261113T071132Z-compare-exp-002-standalone/`
- 10 + 10 交错全新启动，22 场尝试 / 20 场计入 / 2 场无效（全部保留）
- 首帧中位数 **62.092 → 56.089 s（+9.67%）**；两臂取值区间完全分离，无离群驱动
- 四条回归警戒线全过；独立复核 PASS；所有计入场次 QMP quit 干净退出
- 逐项判定见 `T22-ACCEPTANCE.json`

## T22 vs T20 同机交错实测（5+5，preload 臂）

| 指标 | T20 中位数 | T22 中位数 | 改善 |
|---|---|---|---|
| 首帧 | 65.001 s | **56.284 s** | **+13.41%** |
| 页面 | 15754.5 ms | **14711.7 ms** | **+6.62%** |
| renderer_create | 150.317 s | **141.811 s** | **+5.66%** |
| 首绘 | 16420 ms | **15268 ms** | **+7.02%** |
| PSS | 394386 kB | 394063 kB | +0.08%（持平，不主张） |

10 场全部 VALID、runner RC=0、QEMU 退出码 0；首帧两臂区间不重叠；T20 manifest 未变。
证据：`zcode-perf-lab/experiments/20261113T085907Z-t22-vs-t20/summary.json`。
**这闭合了此前"+9.67% 仅在实验室 driver 上测得"的保留项。**

## 重要边界
1. **driver 版本差异（已部分闭合）**：实验室 10+10 复测 +9.67% 是在实验室 driver（cdp34/xkcdp37/xkmono/net-t0-t21）上测得；
   T22 用的是 T20 driver（cdp33/xkcdp36/date +%s/xk-net-t0）。改动所依赖的 `x1-input.sh` 逐字节相同、
   net 脚本仅多两个未使用的 arm 别名，故机制可语义等价迁移；**T22 driver 上的独立复测已由上面的 5+5 交错实测完成（+13.41%）**。
2. 包内 `acceptance-confirmation-t20.json` / `delivery-verify.json` 是 T20 的历史证据副本，未修改；
   **T22 的验收以 `T22-ACCEPTANCE.json` 为准**。
3. 不声称官方得分、资格线、名次、15% 档；不声称 GPU 根因已修复。

## 回退
无需操作：T20 原包完好。评测若指向 T22 即使用本包，指回 `local-finals-t20/` 即回到基准。

## Staging 冒烟（T22 自身启动器）
`python run_staging_vm.py <T22> t22-smoke-01 preload file probe` → `valid=true`、RC=0、QEMU 退出码 0、进程归零。
console 实证 `NET_PRELOAD_BG_PID=70` → `NET_PRELOAD_JOINED rc=0` → `PAGE_OK` → `RENDERER_RUN_END`，
首帧 **56.126 s**、页面 14840.9 ms、PSS 394310 kB。
注意：这是单臂冒烟，**无同场 baseline 对照，不声称在 T22 driver 上复现 +9.67%**；仅证明机制生效与功能完整。

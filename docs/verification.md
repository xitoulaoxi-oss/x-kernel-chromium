# Verification

## 2026-11-23 current

T23 发布配置冷启动 **36/36** 对同源基线 **29/36**，单侧 Fisher **p=0.005667**；默认彩排一键 **8/8**、F2 **14/14**、F4 **1800.57 s / 10 次 / 0 崩溃**；Fast2D 入口 F2 **14/14**、F4 **1800.68 s / 10 次 / 0 崩溃**。独立交付入口 20 场通过 20 场（PASS_20_OF_20），正式 coldstart20 协议未重跑。T23 包的 Linux 入口已在 WSL2 TCG / GICv2 通过自检和一次完整启动，记录为 `WSL_TCG_VERIFIED`；ARM64 KVM / D3000M / 银河麒麟未采证。链接审计对 283 条 Markdown 引用给出 0 缺失、0 越出发布根；`final_acceptance.py` 的 QEMU 检查已区分 running / idle / 环境不可验证。权威数字见 [t23-current-numbers.md](t23-current-numbers.md)。以下 2026-10-30 段落是历史记录。

运行命令见 [tests/USAGE.md](../tests/USAGE.md)，当前结果见 [evidence/README.md](../evidence/README.md)。

页面验收读取实际 URL、readyState、导航身份、完整检查行及总结果；不以色数或标题单独判断。键鼠走真实 QMP 输入，DOM 只读取结果。renderer 角色来自 Chromium API，并与客机 procfs 的 PID、线程数和父进程链核对。

键盘自动化使用客机美式键盘布局，支持可打印 ASCII。含分号或引号的 `type=` 文本用 JSON 字符串表示，例如 `type="A+b; [Test]?"@3`。QMP 拒绝按键或点击时，该步骤返回失败。可用 `tests/f2-chain-t20c.ps1 -InputText 'A+b; [Test]?'` 验证完整回显，另传实际使用的 `-Disk`、`-Kernel` 和独立 `-OutDir`。

## 输入体验探针

从仓库根目录运行以下命令。输出目录需全新，诊断页与启动器单独装载。探针在两个窗口位置用真实 QMP 事件测量键盘回显、鼠标点击落点、滚动方向和拖拽。每次尝试记到 `trials.jsonl`，汇总见 `input-report.json`。

```powershell
python -B tests/input_experience.py --disk submission/local-finals-t23/disk.img --kernel submission/local-finals-t23/kernel/xk-pss-slice-12.bin --wheel-compat --out runs/input-experience-01
```

键盘在发键后等待 CDP 回显事件，记录 QMP 往返、keydown 排队、编辑触发 input、input 到下一帧回调。测量跨宿主与客机的区间时，使用发键前后的 CDP 时间边界，保留与两次边界和事件顺序均相容的范围。点击比较每次归位与从上次实测落点继续移动，后者只在测试页捕获到准确位置且鼠标没有被其他操作者移动时成立。

2026-11-19 修复宿主 PowerShell QMP 回复的 50 ms 轮询等待。相同本地仿真服务中，控制命令的往返中位数 63.00 → 3.57 ms。用 T23 工作盘及内核实跑的 F2 修改前后各 14/14；两个自动点击的宿主截图观测区间均缩短。页面侧按键回显仍按输入探针口径测量。 输入控制报告（`../runs/qmp-interaction-20261119/REPORT.md`）

单独复核滚轮时可传 `--wheel-only`。它分别记录未重设滚动位置、指针离开再进入、以及重设位置时指针停在目标内的事件和滚动距离。

T23 的滚轮专项为 22/22，六组首格 6/6。事件驱动的键盘探针 16/16，首键约 391 ms，其中 keydown 排队 235.5 ms、keydown 回调到 input 99.0 ms、页面 input 到下一帧 33.6 ms，同次 QMP 往返 1.35 ms。 滚轮数据（`../runs/t23-followup-20261119/wheel-first-notch/input-report.json`） · 分段记录（`../runs/t23-followup-20261119/input-event-driven/trials.jsonl`）

首键专项使用 `--key-only` 只测第一个窗口的前八键。再加 `--key-trace` 会通过独立 DevTools 连接输出 `key-trace.jsonl`，并用页面时标配对 renderer 与浏览器主线程事件。三场冷启动复测中，两场完整 trace 均将长延迟定位到首个 RawKeyDown 转发前的窗口事件分发。 首键复测（`../runs/t23-next-20261119/REPORT.md`）

2026-11-17 的双位置实测中，键盘回显 16/16，宿主观察中位数 34.55 ms，首组首键 436.70 ms，页面输入至下一帧回调中位数 6.85 ms。点击两种方式各 18/18 命中，最大落点偏差 0 px。由上次实测落点继续移动将单次动作中位数由 2.40 s 缩短至 1.21 s。拖拽 6/6 到达。滚轮专项 22 次中 16 次触发事件并按方向滚动，六组各自的首格均缺 DOM 事件。首次专项复测已排除滚动边界、重复回左上角和单一方向作为必要条件。

**滚轮首格丢失已定位并单变量修复（2026-11-17）。** 客机侧只读 evdev 探针（`tests/input-wheel-evdev.c`，无 EVIOCGRAB）证明 22 格滚轮全部到达 `/dev/input/event1`，丢失发生在输入设备层之后；把按下与释放放进同一条 QMP 命令（`paired`）也无改善。对照场 `runs/wheel-evdev-paired-20261117T115405Z`：两窗口 × 三模式 22 格中 evdev 全见，但六组首格 `scroll_delta=0`，仅 16/22 通过。根因是 Chromium X11 高精度滚动路径第一次看到轴值时只记录基准、返回零位移。候选只在 Chromium 启动参数增加 `--disable-high-precision-scrolling`（`tests/launch-input-wheel-compat.sh` 经 `XK_WHEEL_COMPAT=1` 注入）；除启动器外，HTML、evdev 读取器、Xorg/JWM 启动脚本逐字节相同。确认场 `runs/wheel-compat-confirm-20261117T120919Z`：两窗口、三模式、上下方向 **21/21 通过，六组首格 6/6**，客机串口含 `INPUT_PROBE_WHEEL_COMPAT --disable-high-precision-scrolling`。裁决见 `runs/input-wheel-verdict.json`（11/11 检查通过）。两次补跑的无 flag 对照均命中已知 S1.5 冷启动停滞（`wait_for_browser` 超时、22 次 connection refused、末帧 28 色），原件保留、未补场；此前的 paired 对照仍是滚轮路径的有效无 flag 基线。

**已并入 T22 交付驱动（2026-11-17，用户授权"并入"）。** 在 `submission/local-finals-t22/build/20261111/renderer/xk-main43.sh` 与工作区 `build/20261111/renderer/xk-main43.sh` 的 Chromium 启动前 `export XK_CDP_ARGS="--disable-high-precision-scrolling"`（5 行含注释与标记），复用既有 launcher 的 `${XK_CDP_ARGS:-}` 钩子；冻结 launcher `xk-x4-cdp33.sh`（`f96c2516…`）与 T20 驱动（`6dc6e7b4…`）逐字节不变。改前原件备份在 `experiments/ITER1/T37/20261116T163908Z/merge-backup-20261117/`，第二处驱动改动记入 `T22-DRIVER-DIFF.txt`。改后立即用 T22 交付路径 `run_staging_vm.py` 跑一场：客机串口含 `XK_WHEEL_FIX --disable-high-precision-scrolling`，Chromium 命令行含该 flag，样本 `valid=true`、四指标齐全、QMP 0.219 s 退出码 0、QEMU 终态 0；8/8 并入检查见 `experiments/ITER1/T37/20261116T163908Z/merge-verify-20261117/merge-verification.json`。单场不用于宣称性能回归或收益。`known-defects.md` 受 manifest 哈希约束未改，并入记录单独落盘。

长测要求不少于 1800 秒、每 120 秒加载一次共 10 次，每次出现新的完成导航；还检查心跳连续性、触发偏差及崩溃/OOM标记。截图统一由 QEMU screendump 生成；原图本地保留。

当前仍有首启 about:blank 和输入停顿。单项成功或恢复成功不能作为严格 20 次首次启动全通过的证据。

## T22 冷启动取证

归档后的 T20 位于 `submission/local-archive/local-finals-t20/`。T22 冷启动探针使用当前 T22 的独立副本，保留启动脚本身份和每次启动的分母。

```powershell
python -B tests/t22_startup_probe.py --attempts 3 --out runs/s15-startup-probe
```

单 QEMU 串行。W1 后串口静默 75 秒，或出现连续三次相同的无窗口 W2 记录时，探针只读记录 QMP 状态、vCPU 和寄存器。它继续等待原运行截止点，输出 `attempts.jsonl`、各场 `acceptance.json` 和 `summary.json`。这些诊断场次的 scope 为 `probe`。

启动签名从原始串口区分 W2 未返回、带 `EnsureConnected` 且进程快照缺 NetworkService 的早期停滞，以及 driver 已结束但缺 CDP 证据。签名用于挑选取证方向。MODE1 的具体因果归属仍需同场对象、队列和等待者证据。

## Historical records (2026-10-30)

以下段落记录当时的失败与阻塞，不再是当前交付状态。

## 2026-10-30 finals task book

- 01 PASS: same-command success/failure pair; failure's four vCPUs sat at the same idle/`restore_irq` PC (QEMU CPU/wall 0.215) while QMP reported running. See startup capture（`../evidence/2026-10-30/finals-tasks/task01/startup-capture/startup-capture.json`）.
- 02 PARTIAL: `rearm_local_timer` now arms a 100 ms fallback idle tick instead of disarming. The random stall was not eliminated.
- 03 FAIL: 11/13 first starts passed, not 20/20. Failures C06/C07 are kept.
- 04 FAIL: the single-session functional round stopped at the first DOM check (`about:blank`); no JS/CSS/input pass was spliced in.
- 05 FAIL: six rounds yielded four valid samples for first frame/page load, zero role-confirmed renderer samples and zero guest-memory samples; no four-metric five-round baseline.
- 06-08 BLOCKED, 09 PARTIAL (crash/stop injected, leak not run), 10 BLOCKED.

Full table: [evidence/README.md](../evidence/README.md) and finals-tasks manifest（`../evidence/2026-10-30/finals-tasks/manifest.json`）.

## 2026-10-30 next phase (12 tasks)

P0 passed: 02 fixed the heredoc delimiter/trim splice and partial-ANSI marker parse (20/20 uploads over 3 cold boots; 6/6 replay); 03 made `-Key` quote-aware, added `wait=`, rejected unknown actions, and separated control-channel/observer errors from target faults.

P1 is partial: 04 has real full-guest stalls but no event-level missing-event trace; 05 found the old two-window `about:blank` failure and passed 4/4 with a first-document check before the second window, but the ordering is not proven and the single-window stall remains.

Gates 06/09/10/11 are blocked, 07 is partial, 08 corrected the metric definitions. No 20/20 or full functional claim is made. Progress package: `submission/release-2026-10-30-next-phase/`.


## 2026-10-31 current candidate review

convergence/01–04阶段完成，固定候选四轮单/双窗口未复现历史停顿，范围为脚本/窗口完成。当前完整功能、20首启、30分钟/10加载与四项五轮尚未执行。本轮只修JS/CSS顶层verdict字段并通过12组离线检查。见 验收与评分（`acceptance-20261031.md`）。

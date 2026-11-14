# Startup diagnosis and task execution

2026-10-30. Task book: [numbered tasks](tasks/00_taskbook.md).

## What was executed

- Preserved historical guest-wide used-memory samples (about 840 MB; raw maximum 841). The project adopts these for its Chromium budget, not as exact summed process RSS.
- Added opt-in host QMP/status/register sampling (`-DiagnosticPollSec`) and `guest/startup-probe.sh`. Rendering flags and kernel binary were unchanged. Diagnostics are not performance measurements.
- First real run reached the guest script but failed with `set: illegal option`: the local process-identity shell script contained CRLF. Corrected the local file to LF and added staging-time rejection. Five staging cases and 25 acceptance regression cases pass.
- Same diagnostic command after the correction returned 0 and verified the actual official HTML document. The failed attempt remains archived.
- A separate run with diagnostic sampling disabled passed keyboard echo, mouse link navigation, and browser-reported renderer ancestry (input subset 2/2). This is not a full functional or 20-start reliability PASS.

## Interpretation

Repeated CPU PCs alone did not establish a deadlock: guest clock samples continued advancing. The retained ELF also exports a binary with a different SHA-256 from the active kernel; its source-line mapping is provisional. No kernel scheduler/IRQ patch was made on that basis. Obtain matching symbols before deeper source-level diagnosis.

Whole-guest physical allocation was additionally sampled as `MemTotal - MemFree`, without subtracting cache. Both diagnostic runs stayed below 1.5G at all recorded samples (sampled maximum about 937 MiB). This supports the project budget rationale; it is not a continuous high-water mark or an exact per-process RSS measurement. See [memory record](../evidence/2026-10-30/memory-budget.json).

## Next actions

1. Capture actual document state before the second window is launched, comparing the single-window success with the previous two-window about:blank failure.
2. Preserve matching kernel/bin/ELF/config metadata; distinguish normal idle from lost progress using clock/serial/QMP jointly.
3. Validate a complete functional run and then twenty independent first starts for a qualified fix candidate.
4. Continue the four-metric baseline and optimization tasks in order.

Curated evidence: [finals-followup](../evidence/2026-10-30/finals-followup/manifest.json). Raw output remains in ignored local experiments/FINALS-RUNS; no browser download caches or VM images were added.

## 2026-10-30 capture and fix attempt

The same two-window command produced one failure and several successes. In the
failure the guest console stopped at `W2 t=15`; QMP still reported `running`
and all four vCPUs sat at the same PC (`ffff8000006e39e0`,
`karch::aarch64::irq::restore_irq` / idle) for 20 samples, while QEMU CPU/wall
was 0.215 against ~1.0 on successful boots. The boundary is the kernel
idle/wakeup path, not Xorg or the renderer. Curated:
[startup-capture](../evidence/2026-10-30/finals-tasks/task01/startup-capture/startup-capture.json).

`rearm_local_timer()` previously disarmed the per-CPU timer when no scheduler
or prepared deadline existed. It now arms a 100 ms fallback idle tick
(`kernel-final.bin` c50075b6…, ELF 1b0c758d…). This removes one unbounded WFI
state, but it did **not** remove the random startup stall: two later attempts
passed 11/13 first starts (C06 browser with 6 processes/no window, C07 console
stop at `W2 t=30`). Readiness-gated first navigation (4/5), in-process GPU (0/1),
no-zygote (0/1) and GICv2 EOI mode 0 (0/1) were tested and not adopted.

Do not read the idle tick as a certified fix. Twenty first starts, one full
functional round and a four-metric baseline are still required.


<!-- convergence-review-20261031 -->

## 2026-10-31最新复核纠偏

解码19、writer模型5、身份8项回归通过；trace6正常dump4096有效且写入违规为0。六次启动为trace5单窗口脚本完成，未做DOM/心跳验收。静态index本来没有T/C测试行，不能据此判页面功能失败。此前全客机idle/timer定位仍是历史线索，最新批次没有同版本停顿因果证据。下一步按 [收敛任务书](convergence/00_taskbook.md)固定候选、有界复现后直接分流验收/修复。


<!-- step02-review-20261031 -->

## acceptance/02输入项启动停滞复核

170500Z/functional2/input停在I2 t=15、wins=0，400秒超时，尚未发送键盘输入。QMP running且同前台shell的排队ps不返回，尚不足以证明全客机死锁。四次复测有两次未开CDP，与原摘要不符；其它两次CDP启动成功也不能证明完整input验收。见 [失败复核](acceptance_execution/14_step02_failure_review.md)与 [同条件取证恢复](acceptance_execution/15_step02_recovery.md)。


<!-- integration-close-20261102 -->

## 2026-11-02整合链复核

functional3五条分项通过，旧400秒停滞未复现。integrated1在x4后运行独立profile的x7，日志有Address in use与Cannot start http server for devtools，失败后guest诊断仍返回。当前优先解决browser/CDP端点归属与目标选择，不改内核或盲加等待。见 [下一步任务书](acceptance_execution/18_next_taskbook_20261102.md)。


<!-- formal-integrated-20261103 -->

2026-11-03正式trace-off同一会话首页、双窗口切换、JS、键鼠、CSS和renderer身份通过；02完成，03可开始。一次通过不证明20次或长测，旧失败保留。原始证据：`experiments/FINALS-RUNS/20261103T021528Z/integrated-next/04/integrated-functional.json`。

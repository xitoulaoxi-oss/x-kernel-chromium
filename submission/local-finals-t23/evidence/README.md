# Kylin ARM64 KVM 证据

## T25 原内核

- [正式 5 区块交错测量汇总](formal-kvm/summary.json)与[逐尝试记录](formal-kvm/attempts.jsonl)。
- Fast2D [F2 单会话 14/14](f2-kvm/fast2d/f2-verdict.json)、[首个滚轮刻度](f2-kvm/fast2d/wheel-first-notch.json)。
- standard [F2 单会话 14/14](f2-kvm/standard/f2-verdict.json)、[首个滚轮刻度](f2-kvm/standard/wheel-first-notch.json)。
- Fast2D [F4 心跳、十轮刷新、崩溃与 OOM 检查](f4-kvm/fast2d/stability30.json)、[串口日志](f4-kvm/fast2d/serial.log)、[浏览器事件](f4-kvm/fast2d/browser-events.json)与[最终 QMP 截图](f4-kvm/fast2d/final.png)。内核 dmesg 日志为空，保留原始文件。
- [历史发行冷启动记录](release-screen.json)对应 T23，作为历史证据保留。
- [证据文件校验清单](MANIFEST.json)。

## T26 Crashpad

- [客机 ptrace 自测](t26-crashpad/ptrace_selftest.log)记录 22/22 通过。
- [原生 MDMP 结构校验](t26-crashpad/validation.json)记录 116,432 B 转储、ARM64 线程上下文和实际栈字节。
- [换核后 Fast2D KVM 回归](t26-crashpad/finals_t25_regression.json)记录 11/11，通过六轮完整 PSS 采样和正常关机。

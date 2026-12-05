# 崩溃取证与首键边界（2026-11-23）

本报告只复核已有原件，不新增符号化或性能主张。

## 受控故障

- T23 受控 SIGSEGV 的串口故障 PC 为 0x400654；用同场保存的匹配 AArch64 ELF 复算为 main+0x54。
- 该结论只覆盖单帧函数位置，不等于真实 Chromium 崩溃的完整栈。
- 原件：runs/t23-submission-20261125/p1-controlled-fault/symbolization.json。

## 真实 Chromium 故障

- Chromium 的 GNU Build ID 已与 Alpine aarch64 chromium-dbg 精确匹配；活体入口地址转换成功。
- 历史真实故障缺少同场地址映射，无法把故障 PC 绑定到该调试文件；完整调用栈与 minidump 均未取得。
- x-kernel 未实现 ptrace，crashpad 报 Function not implemented (38)；这是内核能力缺口，不是伪造转储的理由。
- 结论：不声称真实 Chromium 崩溃已符号化；若发布期间自然出现故障，优先保留同场 PID、PC、Build ID 和最小映射证据。
- 原件：runs/t23-submission-20261125/P1-crash-symbolization.md、p1-chromium-module/module.json、p1-live-chromium-maps/entry-symbolization.json。

## 首键延迟

- 4 次冷启动、32/32 个真实按键通过；首键回显 409.63–492.55 ms，后续按键回显中位数 48.96–55.29 ms。
- 浏览器从窗口事件分发到 OnKeyEvent 为 172.95–178.98 ms，随后转发 RawKeyDown 为 3.39–4.69 ms。
- 慢点位于窗口事件分发前段，具体调用仍未定位；只作为当前边界，不作为优化收益。
- 原件：runs/t23-submission-20261125/first-key/summary.json。

## 边界

- 不把受控故障当作真实 Chromium 崩溃。
- 不把首键长尾归因到内核或 Chromium 的单一函数。
- 不声称 minidump、完整栈或 GPU 根因已取得。

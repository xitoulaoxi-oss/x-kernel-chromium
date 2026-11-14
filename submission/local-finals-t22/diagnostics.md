# 诊断

## 崩溃

使用 CDP `Browser.crash`：browser pid 142，`CDP_BROWSER_CRASH_SENT`，进程状态 `gone`，`/json/version` 不再响应；crashpad `settings.dat` 与 Chromium stderr 尾保留在 [crash-console.log](./evidence/crash-console.log)。状态见 [crash-evidence.json](./diagnostics/crash/crash-evidence.json)。

限制：dmesg 为空，crashpad 日志显示 `ptrace: Function not implemented`，没有生成 minidump；因此只声称进程退出与串口/crashpad 证据，不声称完整栈转储。

## 停滞

[stall-analysis.json](./diagnostics/stall/stall-analysis.json) 区分客机整体停滞与页面提交停滞；含 W2/watchdog 时间轴。

## 泄漏

[pss-timeseries.json](./diagnostics/leak/pss-timeseries.json) 保留 5 条 PSS 轮次序列；这是趋势诊断能力，不声称通过受控泄漏正例。

## 工具

[xkcrash.c](./tools/xkcrash.c)、[xknewwindow.c](./tools/xknewwindow.c)、[build_diagnostics.py](./tools/build_diagnostics.py)、[cold_start_20.py](./tools/cold_start_20.py)、[final_acceptance.py](./final_acceptance.py)。

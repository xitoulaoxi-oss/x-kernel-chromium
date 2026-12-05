# T23 跨层诊断演示

在 x-kernel 客机的 Chromium 中运行。界面从逐场账本重算启动有效场次和性能中位数，回放内核 epoll 回归断言与 Chromium GPU channel trace。证据下载包含逐场记录、来源路径和 SHA-256。

## 启动

在包含 T23 包和 `runs` 证据目录的工作树中执行。启动脚本依赖 Windows PowerShell、仓库现有 Python 和 QEMU。关闭 QEMU 窗口可结束演示。也可以在输出目录创建 `stop` 文件，入口会走正常关机流程。

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\demo\cross-layer\run-demo.ps1
```

页面的 **现场运行 Unix socket 探针** 会在当前客机执行 `guest/socket-epoll-check`。程序用 `socketpair(AF_UNIX, SOCK_STREAM)` 分别做 100 次水平触发和 100 次边缘触发请求应答，界面显示进程退出码和实跑记录。该检查覆盖普通 Unix socket readiness。并发通知触发的内核回归由同一确定性单测的前后日志单独佐证。浏览器显示的现场耗时包含本机 HTTP 请求及进程开销。

- **epoll 冷启动回放** 同时核对等待者计数、失效场次和 T23 发布配置的 36+36 对照。
- **GPU 启动回放** 展示单场 trace 内的嵌套阶段、关闭启动 trace 的 6+6 性能筛查，以及独立 WebGL1/2 上下文创建和像素读回复测。

演示使用 T23 镜像的 QEMU snapshot，页面和探针服务在会话内启动。正式 T23 入口使用交付页和原启动参数。

## 自动验收

```powershell
python -B .\demo\cross-layer\verify_guest.py --out .\runs\demo-cross-layer-verification
```

提供新的输出目录。验收脚本在客机 Chromium 中用 QMP 键盘触发实测和页面切换，用 CDP 核对回放、计数及进程输出，并保存客机截图和 `verification.json`。

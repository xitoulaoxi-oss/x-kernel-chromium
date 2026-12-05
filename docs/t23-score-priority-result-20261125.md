# T23 计分优先执行结果（2026-11-25）

## P0 D6-001 对 jwm-settle-2 standard 8+8

- 8 块/16 次尝试，D6 有效 **7/8**，候选 **8/8**；D6 block2 DRIVER_TIMEOUT 保留失败，不补场。
- 首帧点估计 **23.345%**，逐对中位 23.744%，配对 Bootstrap 95% **22.406-24.363%**；区间下限过 15%。
- standard 首帧原从严 **0.5 -> 1 分**；原点估计 1 分加强；未跨 30% 档，点估计分不变。
- 页面 12.036%、renderer 2.642%；D6 PSS 不可用。

## P1 正式 T23 对候选 standard 8+8

- 16 次尝试；正式 **8/8 PASS**，候选 **7/8 PASS**；pair-02-B incomplete PSS round 无效，保留不补。
- 7 个共同有效对：首帧中位 **-10.483%**、7/7 更快；页面 **+0.623%**（最大 +1.650%）；renderer **-1.597%**；PSS 中位 **+0.277%**（最大 +0.581%，pair8 为 -6.274%）。
- 页面/PSS 未越相对护栏；正式入口 actual staged y3 为 sleep 2（7970d0e8）。

## 功能与长稳

- F2 单会话 **14/14 PASS**：指定页、T1-T6、真实键盘回显、鼠标跳转、CSS C1-C6/几何、双窗口、A->B->A、Alt+Tab 截图、最终帧非空。
- F4 **PASS**：hold 1800 s、总墙钟 1940.5 s、10/10 次加载、最大漂移 0.11 s、62 心跳、0 崩溃、最终 835 色；静默 hold 的 QMP 超时按设计记录但 QEMU 正常退出。
- 滚轮、拖拽、视频专项本轮未跑，列后续。

## Fast2D 隔离

- 正式 Fast2D 入口保持原 guest/y3-jwm-stock.sh（sleep 5，SHA-256 88d322...）；候选只用于 standard，不替换 Fast2D。
- 既有 Fast2D 页面 +2.231% 的拒绝结论不变。

## 计分与状态

- SCORE-DELTA.json：点估计总分 56-58 不变；从严总分 **55.5-57.5 -> 56.0-58.0**（standard 首帧 strict +0.5）。
- 官方名次 16 分、答辩 35 分、统一平台资格仍未采证。
- 正式包/原始 A 未改；QEMU 终态 0；merge_allowed=false。
- 实验室原件：expriment-perf/runs/t23-score-priority-and-fixes-20261125T021500Z/。
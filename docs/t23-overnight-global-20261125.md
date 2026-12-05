# T23 夜间全局 8+8 摘要（2026-11-25）

- standard 临时基线晋升 **jwm-settle-2**：对 mem-input-ready 首帧逐对中位 -4.412%，8/8 更快；页面 +1.697%，renderer -1.563%，PSS +0.082%；16/16 PASS。
- 累计对原始冻结 A：首帧 -11.315%，8/8；页面 -2.081%；renderer -1.427%；PSS 中位 -0.076%，第 5/7 对 +7.48/+7.93% 双峰尾部。
- Fast2D jwm-settle-2：首帧 -6.067%，8/8，但页面中位 +2.231% 超过 +2% 护栏，拒绝；Fast2D 指针保留 mem-input-ready。
- JWM sleep1 两组首帧 -4.091%/-3.511%，分别有 PSS +7.9% 尾部、页面单对 +13.01%；x2 3 s->1 s 第 1 对慢 4.36%，1/8 中止；均未晋升。
- 正式包和原始 A 未改；QEMU 终态 0；merge_allowed=false。
- 实验室原件：expriment-perf/runs/t23-overnight-global-20261125T011600Z/（SUMMARY、STATUS、BASELINES、reports、kept）。

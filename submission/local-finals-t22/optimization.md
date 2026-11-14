# 优化证据

## 机制

preload 在启动 Chromium 前预读官方页与 Chromium 二进制；预热成本 0–1 s，计入会话。control 臂是 5 s 启动延迟安慰剂。

## 两组对照

1. 首个可运行版本 before → 当前候选 preload：首帧 -7.49%，页面加载 **-14.12%**，renderer +4.01%；这是整体候选变化。
2. 当前候选 before → 当前候选 preload：首帧 -6.51%，页面加载 -11.21%，renderer +4.39%；这是 preload 机制本身。

结论：页面加载达到 5% 档证据，15% 档未达到；renderer 变差，不把总差异全归因 preload。PSS 在首个可运行版本上不可用，因此 `NOT_COMPARABLE`。

证据：[optimization-official-preload.json](./evidence/optimization-official-preload.json)、[optimization.json](./optimization.json)、[benchmark-data.json](./benchmark-data.json)。不写官方优化得分、现场名次或答辩分。

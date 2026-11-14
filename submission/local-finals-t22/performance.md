# 性能与资源

## 四指标

当前冻结基线三臂各 5 个有效样本，合计 15/15；F2 14/14、F4 10/10、冷启动 20/20。原始汇总见 [four-metrics.json](./evidence/four-metrics.json) 与 [benchmark-data.json](./benchmark-data.json)。

| 臂 | 首帧中位数 | 页面加载中位数 | renderer 中位数 | PSS 峰值中位数 |
|---|---:|---:|---:|---:|
| before | 66.891 s | 16937.1 ms | 144.320 s | 394094 kB |
| control | 76.829 s | 17235.4 ms | 154.712 s | 394078 kB |
| preload | 62.535 s | 15038.5 ms | 150.652 s | 394655 kB |

本地资格线证据：15 场 R55 门全通过，客机峰值 1.163 GB < 1.5 GB 预算；现场统一平台确认仍待组委会执行。

## 官方 before/after

以首个可运行版本 baseline 与当前候选 preload 对照：首帧 -7.49%，页面加载 **-14.12%**，renderer +4.01%。当前候选包含后续内核插桩与 `--disable-gpu`，不把总差异全归因 preload。15% 档未达到，只保留 5% 档证据链；现场名次 16 分不计。

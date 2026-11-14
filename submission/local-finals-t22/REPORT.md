# 任务书 20 总报告

## 结论

当前包的裁决为 `DELIVERY_READY`，证据来自原始串口、QMP 截图、R55 门与工作副本 rootfs。所有数字都可由 [final_acceptance.py](./final_acceptance.py) 重算；结果见 [acceptance-confirmation-t20.json](./acceptance-confirmation-t20.json)。

当前基线：`artos/xk-pss-slice-12` 固定候选；`--disable-gpu` 仅作为当前可复现的软件回退路径，不宣称修复了 GPU 根因。

## 五项闭合

1. **官方 baseline**：[baseline-provenance-final.json](./evidence/baseline-provenance-final.json) 记录 `OFFICIAL_BASELINE_CLOSED`。`first-runnable` tag 是事后按路径重建；clean-rebuild rc=0、功能读数与归档 keepalive 同量级；R24 的 `8253a4cc…` 原二进制经哈希全盘检索未找到，别名冲突明确记为不可取得。
2. **同口径对照**：5 场 first-runnable baseline 与 5 场当前候选 preload；共同端点只有首帧、页面加载、renderer 创建。baseline 的 PSS 不可用，stat22=0，均不填有效值。
3. **最终回归**：当前基线 F2 **14/14**；F4 **10/10** 次加载、1800 s 稳定；20 次唯一冷启动 **20/20**。失败分母保留在 [attempts.jsonl](./evidence/attempts.jsonl)。
4. **诊断与交付**：CDP `Browser.crash` 已让 browser 进程退出；停滞与 PSS 时间序列可复核；一键 staging 真实渲染，QMP 关闭 **0.195 s**；[final.png](./media/final.png) 与 16 s [demo-18s.mp4](./media/demo-18s.mp4) 可播放并复核。
5. **得分纪律**：本地保守估计 **55-57/65**，见 [score.json](./score.json)；不含现场名次、答辩分或未经证明的官方优化得分。

## 关键数字

- 首帧：baseline 中位数 66.913 s → 当前 preload 复现 61.904 s，描述性变化 -7.49%。
- 页面加载：baseline 中位数 16978.2 ms → 当前 preload 复现 14581.2 ms，描述性变化 **-14.12%**；**5% 档证据**，15% 档未达到。
- renderer 创建：baseline 144.035 s → 当前 preload 149.816 s，变差 +4.01%。
- F2 **14/14**，F4 **10/10**、1800 s，冷启动 **20/20**。
- staging：首帧 68.26 s、页面 17461.6 ms、renderer 144.919 s、PSS 394470 kB；关闭 **0.195 s**，≤5 s。
- 四指标三臂正式批次 15/15 有效；R55 门均通过；客机峰值 1.163 GB < 1.5 GB 本地预算。
- 完整数据见 [benchmark-data.json](./benchmark-data.json)、[optimization.json](./optimization.json)。

## 不声称的边界

- 现场名次 16、答辩 10 不纳入本地估计；上游 PR 9 单列。
- 15% 优化档未达到；不把整体候选变化全归因 preload。
- clean-rebuild 与归档二进制不是逐字节相同；Rust 构建路径、时间戳、Cargo.lock 会改变哈希，这里只证明源码 tag 的功能等价。
- 旧 baseline 的 PSS 与 stat22 不可比。
- F4 包装脚本曾出现一次非致命 UTF-8 解码线程警告，子进程返回 0，且 [load30.json](./evidence/load30.json) 与 [stability-load.json](./evidence/stability-load.json) 均有效。
- `FINALS-RUNS/20261111T0350Z` 的会话开始时间已补入 run-index；不把它写成官方现场结果。

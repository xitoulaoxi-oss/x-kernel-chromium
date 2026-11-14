# local-finals-t20 — 当前交付包

**结论：`DELIVERY_READY`。** 当前候选是 `xk-pss-slice-12.bin` + `--disable-gpu`。本地保守证据覆盖度 **55-57/65**，不是官方得分。

- 内核产物副本：[xk-pss-slice-12.bin](./kernel/xk-pss-slice-12.bin)
- 工作盘副本：[disk.img](./disk.img)，三张官方页与 `/etc/kiosk/url` 已写入 rootfs
- 一键复现：[run.ps1](./run.ps1)；入口调用 [run_staging_wrapper.py](./run_staging_wrapper.py) 与 [final_acceptance.py](./final_acceptance.py)
- 从原始证据重算：[acceptance-confirmation-t20.json](./acceptance-confirmation-t20.json)
- 数据：[score.json](./score.json)、[benchmark-data.json](./benchmark-data.json)、[optimization.json](./optimization.json)、[delivery-verify.json](./delivery-verify.json)

复现命令：在本目录运行 `./run.ps1`。它会清理宿主代理变量、启动一次全新 QEMU、写 [staging-sample.json](./evidence/staging-sample.json)、通过 QMP `quit` 关闭，再从原始证据重算验收。

不声称：官方得分、现场名次、答辩分、15% 优化档、源码到二进制的逐字节等价性。现场名次 16 分、答辩 10 分已排除；已合并上游 PR 9 分单列。

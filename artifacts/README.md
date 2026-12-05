# 内核资产

正式版本使用 **T26 Watchdog Off v2**。在完整运行包内，正式跑分入口使用 `finals-t25/kernel/xk-t26-crashpad.bin`。开发目录 `submission/local-finals-t23/kernel/` 中的同名文件使用同一摘要。

从本目录验证开发目录的内核：

```sh
sha256sum -c SHA256SUMS.txt
```

编译配置与 ext4 回退补丁见[补丁说明](../patches/README.md#t26-watchdog-off-v2)。运行包用法和验收见[正式交付](../submission/README.md)。

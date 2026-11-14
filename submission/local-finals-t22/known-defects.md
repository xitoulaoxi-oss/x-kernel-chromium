# 已知限制

1. 首个可运行版本 baseline 的 PSS 接口与 stat22 不可用；只比较三个共同端点。
2. R24 的 `8253a4cc…` 原二进制未找到；clean-rebuild 证明的是 first-runnable tag 的功能等价，不是逐字节再现。
3. `--disable-gpu` 是软件回退路径；GPU 根因未证实。
4. browser pid 仍通过 browser 级 CDP processInfo 获取。
5. 15% 优化档未达到；本地估计 55-57/65，现场名次与答辩分不计。
6. F4 包装脚本出现一次非致命 UTF-8 解码线程警告，子进程和结果文件均通过。

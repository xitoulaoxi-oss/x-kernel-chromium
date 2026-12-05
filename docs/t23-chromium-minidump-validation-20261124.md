# T23 标准 minidump 外部读取器验收（2026-11-24）

批次 `t23-chromium-minidump-validation-20261124T135303Z`。**外部工具已读通修正版的部分字段，Breakpad 格式验收仍未通过。QMP 键入回显成立，点击命中和逐次导航完成待证。自然窗零故障上下文，原生 Crashpad 仍阻断。** [任务书](tasks/t23-chromium-minidump-validation-20261124.md) · [上轮验收](t23-chromium-observer-and-dump-20261124.md)

| 项 | 裁决 | 复核结果 |
|---|---|---|
| 标准 minidump | 外部部分读回，Breakpad 格式待修 | 外部 `minidump 0.0.24` 读出 AArch64、线程 152、异常地址 `0x1a42c8c`。Breakpad 异常流尺寸与 ARM64 context 布局复核未过。 |
| 原生 Crashpad | `MINIDUMP_BLOCKED` | `ptrace` 未实现，无原生产物；标准 MDMP 不作替代声明 |
| 输入回显 | 键入通过，点击部分覆盖 | QMP 键入唯一文本 `xke025`，DOM 精确回显。点击落在 BODY，焦点由 CDP 设置。 |
| 逐次导航 | 部分覆盖 | 8 次启动请求，5 次标题匹配，9 个不同页面 target。脚本自编 `loader_id`，缺 CDP 的同次导航完成证据，观察器收尾中断。 |
| 自然故障 | `NO_NATURAL_FAULT_OBSERVED` | 1 窗，预登记 180 s，客机负载首尾 189 s，观察器首尾 434 s，零故障上下文。 |

**目录修复已验证。** 用 `minidump 0.0.24` 重读两版文件，旧 670 B 原型被拒绝，新 930 B 文件（SHA-256 `c20bb849…`）的流目录与外部工具的基础字段读回通过。CLI 与 API 来自同一 Python 工具。CLI 返回 0，原件另有 PEB 读取报错。原 16 项检查含项目自己的 context 读回。

**Breakpad 格式复核。** 实际 ExceptionStream 仅 **48 B**。Breakpad 的 `MDRawExceptionStream` 含固定异常参数数组，结构为 **168 B**，其读取器要求流尺寸匹配。ARM64 context 在 flags 后缺 4 B 的 CPSR 字段，按 Breakpad 寄存器位置读取 PC 得 `0x0`，项目按本批写入的位置读得 `0x1a42c8c`。异常记录里的地址与寄存器上下文 PC 分别验收。 [Breakpad 读取器](https://raw.githubusercontent.com/google/breakpad/main/src/processor/minidump.cc) · [异常结构](https://raw.githubusercontent.com/google/breakpad/main/src/google_breakpad/common/minidump_format.h) · [ARM64 context 定义](https://raw.githubusercontent.com/google/breakpad/main/src/google_breakpad/common/minidump_cpu_arm64.h)

**负载证据复核。** 输入窗 QMP 点击 y=616，超过视口高度 607，落到 BODY。CDP 设置 INPUT 焦点后，QMP 键入的唯一文本精确回显。循环窗的标记由 shell 按轮次生成，结束条件为固定等待后检查标题。CDP 页面 target 快照未与每次导航的完成事件绑定。循环窗通用检查 **8/9**，含观察器收尾中断。

共 5 场 QEMU（3 采用、2 诊断保留）。资产全匹配、T23 包 `check_assets` PASS、链接 332 条 0 缺失 0 越界、QEMU 终态 0、`merge_allowed=false`、零上传。

**整体未完成。** Breakpad 格式、逐次新导航完成和自然故障栈待证。原生 Crashpad 保留 `MINIDUMP_BLOCKED`，沿用此前受控场的 `ptrace` 未实现证据。

实验原件（本地实验区）：`D:/x-kernel-dsh-bridge/submission/expriment-perf/runs/t23-chromium-minidump-validation-20261124T135303Z/`（含 `PLAN.json`、`PREFLIGHT.json`、`STATUS.json`、`INDEPENDENT-REVIEW.json`、`STANDARD-MINIDUMP-ACCEPTANCE.json`、`tool/`、`minidump/`、`REPORT.md` 与各场原件）。

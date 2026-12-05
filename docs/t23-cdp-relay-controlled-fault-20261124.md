# T23 CDP 中继与 Chromium 受控栈独立验收

2026-11-24。**只读 CDP 往返通过，两场 Chromium 受控故障各复算出 9 个栈位置。** 任务书的采集清单仍有缺项。复核使用原始串口、暂存清单、映射、触发账本和匹配的调试符号，保留原始批次。 [任务书](tasks/t23-cdp-relay-controlled-fault-20261124.md)

## 试次与取证结论

| 试次 | 独立复核结果 |
|---|---|
| `p0-relay` | 首次只读尝试缺客机查询记录，未通过。 |
| `p0-relay2` | 两份客机查询与宿主查询的 UUID 相同，宿主保存的 `Browser.getVersion` 请求及回执 ID 均为 `915932`。指定页完成，renderer、PSS、R55 串口证据齐备。无截图及本场浏览器映射原件。 |
| `p1-attempt-01-maps-not-exported` | 已发出受控请求。串口有故障上下文，缺同场映射，无法复算。 |
| `p1-attempt-02-serial-interleave` | 串口命令交错，受控请求未发出。 |
| `p1-01` | 触发 ID `960534`，故障线程 PID/TID `152/152`、启动时标 `2336`。SIGTRAP，9 个位置可复算。 |
| `p1-02` | 触发 ID `987843`，故障线程 PID/TID `152/152`、启动时标 `2324`。SIGTRAP，9 个位置可复算。 |

只读 **1/2** 场验通，受控 **3/4** 场发出请求、**2/4** 场取得可复算栈，其中正式采集的两场均取得部分栈。三场有效取证各核对 14 个暂存文件、指定页、renderer、PSS 和 R55 原始记录。6 场 QMP 均正常退出，返回码为 0。

两场受控原件的故障线程身份与本场 CDP 身份、故障前保存的映射一致。两场的原始映射 SHA-256 均为 `203b4e91fac6bd2ad3764c33994dd0115aa071e0b397505fb742ea17aba6f755`。调试文件 Build ID 复核为 `d5707342d524a86eb6c554063d6e045bc5e0b0ec`，与 Chromium 模块记录及冻结盘身份匹配。 [模块身份](../runs/t23-submission-20261125/p1-chromium-module/module.json)

| 栈位置 | 客机地址 | ELF 地址 | 符号 |
|---:|---|---|---|
| 0 | `0x1a42c8c` | `0x1a32c8c` | `content::ContentMainDelegate::TerminateForFatalInitializationError` |
| 1 | `0x379f3b8` | `0x378f3b8` | `v8_crdtp::UberDispatcher::DispatchResult::Run` |
| 2 | `0x43f7a30` | `0x43e7a30` | `content::DevToolsSession::HandleCommandInternal` |
| 3 | `0x43f795c` | `0x43e795c` | `content::DevToolsSession::HandleCommand` |
| 4 | `0xc764f10` | `0xc754f10` | `ChromeDevToolsSession::HandleCommand` |
| 5 | `0xc76244c` | `0xc75244c` | `ChromeDevToolsManagerDelegate::HandleCommand` |
| 6 | `0x43f7888` | `0x43e7888` | `content::DevToolsSession::DispatchProtocolMessageInternal` |
| 7 | `0x43f7418` | `0x43e7418` | `content::DevToolsSession::DispatchProtocolMessage` |
| 8 | `0x43dd704` | `0x43cd704` | `base::internal::Invoker<…>::RunOnce` |

## 证据范围

- **只读通道。** `p0-relay2` 的三端身份及请求回执可独立对账，通道层记 `CDP_RELAY_VALIDATED`。该场的完成行确实存在。离线去掉完成行但保留查询结果时，现有校验器仍接受，因此完成行超时门尚未闭合。
- **受控故障。** 两场的故障指令地址和 8 条栈记录共解析出 9 个位置，均在 `frame_limit` 截断，栈证据记 `CONTROLLED_CHROMIUM_STACK_PARTIAL`。受控场的宿主查询和只读 WebSocket 回执仅存摘要，原复算用客机结果和摘要拼回这些字段。触发账本记录发送和回执超时，另有内核故障现场。缺独立的浏览器退出记录，退出与回执的先后顺序待证。
- **自然故障与转储。** 上轮六场 `NO_NATURAL_FAULT_OBSERVED` 仍有效。受控栈仅覆盖该诊断路径。两场串口均出现 `ptrace` 未实现，未见可读转储，维持 `MINIDUMP_BLOCKED`。 [自然观察与发布内核取证](t23-chromium-fault-stack-20261124.md)

正式包与实验母本的清单、发布内核、盘、页面、诊断内核与配置、调试文件哈希均与预检吻合。该结果归属隔离诊断批次，`merge_allowed=false`。

本机原始批次位于 `D:/x-kernel-dsh-bridge/submission/expriment-perf/runs/t23-cdp-relay-controlled-fault-20261124T064626Z/`。各场的 `console.log`、`result.json`、`shutdown.json` 及受控场的 `browser-crash-trigger.json`、`early-*.maps` 为复核输入。三场采用的串口 SHA-256 依次为 `a18840bdb645b05099a357a7ceea19ce25d59848601d423ee7e8062ce2258888`、`13770fcbbfdd9ef5e3cb4dd9acdbc671caeabbf0881b6cf18c10eae75649549c`、`ebd95949a891d687325437107dd6a445c6a41930bf765f4ef2b8324c67af554b`。

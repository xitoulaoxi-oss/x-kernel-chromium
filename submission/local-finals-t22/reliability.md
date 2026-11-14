# 可靠性

- F4：1800 s 稳定窗口，10/10 次计划加载，最大漂移 0.11 s，末帧 835 色，无 browser 重启；[stability-load.json](./evidence/stability-load.json)。
- 冷启动：20/20 独立 `-snapshot` boot，20 个唯一 nonce 与 QEMU 命令；23 次尝试的完整分母见 [cold-start-20.json](./evidence/cold-start-20.json)。
- F2：当前基线单会话 14/14，含双窗口、键鼠、JS/CSS、进程角色与 A→B→A；[f2-verdict.json](./evidence/f2-verdict.json)。
- staging：一次全新 VM，样本有效，末帧非空白；QMP `quit` 后进程 0.195 s 退出，退出码 0；[staging-shutdown.json](./evidence/staging-shutdown.json)。
- 失败保留：F2 曾有宿主代理变量冲突、客机停滞、第二窗口不可用、CDP 工具参数缺失，全部在 [attempts.jsonl](./evidence/attempts.jsonl) 记分母。

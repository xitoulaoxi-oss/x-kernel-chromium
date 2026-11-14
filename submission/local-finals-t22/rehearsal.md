# 三场景彩排

1. 功能演示：F2 单会话 14/14，从 interaction 页、JS/CSS、键鼠到双窗口 A→B→A；见 [f2-verdict.json](./evidence/f2-verdict.json)。
2. 稳定演示：F4 1800 s、10/10 加载；关键截图用于 16 s 视频 [demo-18s.mp4](./media/demo-18s.mp4)。
3. 故障演示：CDP `Browser.crash` 后保留 [crash-console.log](./evidence/crash-console.log)，可现场复算 browser pid、进程退出、crashpad 路径与串口日志。

人工干预点：F2 曾因宿主代理变量大小写重复导致工具未启动，已在一键脚本中清理；当前无需人工恢复。

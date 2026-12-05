#!/usr/bin/env python3
"""Desktop and terminal launcher for the x-kernel Kylin showcase."""

import argparse
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import time
from uuid import uuid4


BASE = Path(__file__).resolve().parent.parent
NIRI = BASE / "niri-desktop-lab"
FINALS = BASE / "finals-t25"
NIRI_RUNNER = NIRI / "scripts/run_niri.py"
NIRI_DISK = NIRI / "disk/xk-niri-stage3-aarch64.img"
NIRI_DESKTOP_QEMU = NIRI / "host-qemu/qemu-desktop"
NIRI_STOCK_QEMU = NIRI / "host-qemu/qemu-build/qemu-system-aarch64"
SMP_KERNEL = NIRI / "kernel/xk-niri-smp8.bin"
T25_ROOT = Path("/tmp/xk-finals-runs")
RENDER_NODE = "/dev/dri/renderD128"

MODES = (
    ("niri", "Niri 现代 VirGL 桌面"),
    ("t25", "决赛跑分 · T26 内核"),
)
PRESETS = (
    ("720p", "720p\n1280 × 720 · 1×"),
    ("1080p", "1080p\n1920 × 1080 · 1×"),
    ("2k", "2K\n2560 × 1440 · 1.25×"),
    ("4k", "4K\n3840 × 2160 · 2×"),
)
QUALITY = ("perf", "balanced", "ultra")
GPU_MODES = (("system", "系统默认"), ("performance", "性能"))
DISPLAYS = (
    ("gtk,gl=es", "GTK · OpenGL ES"),
    ("egl-headless", "EGL 无窗口"),
)
AUDIO = (("auto", "自动播放"), ("verify", "静音校验"), ("off", "关闭"))
WALLPAPERS = (("starry", "梵高 · 星空（默认）"), ("video", "Waguri · 二次元少女"),
              ("deathstar", "死星 · 鼠标视差"), ("static", "极光静态"))
SCALES = (("auto", "自动"),) + tuple((s, f"{s}×") for s in ("1.0", "1.25", "1.5", "2.0"))
T25_MODES = (("fast2d", "Fast2D\n2D 加速"), ("standard", "Standard\n标准基准"))
ACCEL = (("kvm", "KVM · 硬件加速"), ("tcg", "TCG · 软件仿真"))
ACTIONS = (("full", "完整跑分"), ("check", "仅预检 · check-only"))
BENCHMARK_STAGES = {
    "preflight": "检查加速器与交付文件",
    "boot": "启动无窗口客机",
    "workload": "启动 Chromium 并加载测试页面",
    "sampling": "采集 Chromium 与桌面内存",
    "collect": "保存测量证据并关闭客机",
    "verify": "校验跑分结果",
}


def new_run_id():
    now = datetime.now(timezone.utc).strftime("%y%m%dT%H%M%SZ")
    return f"launcher-{now}-{uuid4().hex[:6]}"


def t25_destination(value, run_id):
    requested = Path(value).expanduser() if value else T25_ROOT / run_id
    if not requested.is_absolute():
        raise ValueError("输出目录必须是 /tmp/xk-finals-runs/ 下的绝对路径。")
    resolved = requested.resolve()
    if T25_ROOT.resolve() != T25_ROOT or T25_ROOT not in resolved.parents:
        raise ValueError("输出目录必须是 /tmp/xk-finals-runs/ 下的子目录。")
    return resolved


def cpu_affinity_prefix(vcpus):
    """Choose vcpus host CPUs from the launcher's current affinity mask."""
    taskset = shutil.which("taskset")
    cpu_root = Path("/sys/devices/system/cpu")
    try:
        allowed = sorted(os.sched_getaffinity(0))
    except (AttributeError, OSError):
        return []
    if not taskset or len(allowed) <= vcpus:
        return []

    def cpu_attribute(cpu, name):
        try:
            return (cpu_root / f"cpu{cpu}" / name).read_text().strip()
        except OSError:
            return ""

    for metric in ("cpu_capacity", "cpufreq/cpuinfo_max_freq"):
        values = {cpu: cpu_attribute(cpu, metric) for cpu in allowed}
        if all(value.isdecimal() for value in values.values()):
            allowed.sort(key=lambda cpu: (-int(values[cpu]), cpu))
            break

    cores = {}
    siblings = []
    for cpu in allowed:
        core = cpu_attribute(cpu, "topology/thread_siblings_list") or str(cpu)
        if core in cores:
            siblings.append(cpu)
        else:
            cores[core] = cpu
    selected = sorted((list(cores.values()) + siblings)[:vcpus])
    return [taskset, "-c", ",".join(map(str, selected))]


def supports_cpu_pinning(cfg):
    return cfg["mode"] == "niri" or (cfg["t25_accel"] == "kvm" and not cfg["check_only"])


def cpu_pinning_requested(cfg):
    requested = cfg.get("pin_cpu")
    if requested is not None:
        return requested
    return cfg["mode"] == "t25" and cfg["t25_mode"] == "fast2d"


def build_command(cfg):
    """Return the exact guarded invocation shown in the command preview."""
    run_dir = None
    if cfg["mode"] == "niri":
        smp = str(cfg.get("smp", 4)).strip()
        memory = cfg["mem"].strip().upper()
        if not re.fullmatch(r"[1-9][0-9]*", smp):
            raise ValueError("vCPU 核心数须为正整数。")
        if not re.fullmatch(r"[1-9][0-9]*[MG]?", memory):
            raise ValueError("内存须为正整数，单位可用 M 或 G，省略单位时按 MiB。")
        cwd = NIRI
        run_dir = Path("/tmp") / ("xk-niri-" + cfg["run_id"])
        native_window = cfg["display"] == "gtk,gl=es" and cfg["preset"] in ("720p", "1080p")
        qemu = NIRI_DESKTOP_QEMU if native_window and NIRI_DESKTOP_QEMU.is_file() else NIRI_STOCK_QEMU
        command = [
            "python3", "-B", "scripts/run_niri.py", "--accel", "kvm",
            "--preset", cfg["preset"], "--refresh-hz", "60",
            "--quality", cfg["quality"], "--niri-scale", cfg["niri_scale"],
            "--display", cfg["display"], "--audio-bridge-mode", cfg["audio"],
            "--mem", memory, "--run-dir", str(run_dir), "--smp", smp,
            "--disk", str(NIRI_DISK), "--host-weather",
            "--append", "loglevel=error xk.wallpaper=" + cfg.get("wallpaper", "starry"), "--qemu",
            str(qemu),
        ]
        vcpus = int(smp)
        if vcpus > 4:
            command += ["--kernel", str(SMP_KERNEL)]
        if native_window:
            command += ["--size-gtk-window", "--suspend-kylin-compositor"]
        if cfg["display"] == "egl-headless":
            command += ["--egl-gles", "--rendernode", RENDER_NODE]
        if cfg.get("gpu_mode", "system") == "performance":
            command += ["--gpu-mode", "performance"]
    else:
        vcpus = 4
        cwd = FINALS
        command = ["sh", "./run.sh", "--accel", cfg["t25_accel"]]
        if cfg["t25_mode"] == "fast2d":
            command.append("--fast-2d")
        if cfg["check_only"]:
            command.append("--check-only")
        else:
            run_dir = t25_destination(cfg["t25_out"], cfg["run_id"])
            command += ["--live", "--out", str(run_dir)]
    if supports_cpu_pinning(cfg) and cpu_pinning_requested(cfg):
        command = cpu_affinity_prefix(vcpus) + command
    return ["../start-launcher.sh", "--guard-" + cfg["mode"]] + command, cwd, run_dir


def format_command(command, cwd):
    return f"cd {shlex.quote(str(cwd))} && {shlex.join(command)}"


def run_cli(cfg, interactive):
    if interactive:
        print("Rust x-kernel 展示启动器 · 终端模式")

        def choose(key, label, choices):
            values = [value for value, _ in choices]
            while True:
                answer = input(f"{label} [{'/'.join(values)}，默认 {cfg[key]}] ").strip()
                if not answer:
                    return
                if answer in values:
                    cfg[key] = answer
                    return
                print("请选择列表中的值。")

        choose("mode", "启动模式", MODES)
        if cfg["mode"] == "niri":
            for key, label, choices in (
                ("preset", "分辨率", PRESETS), ("niri_scale", "缩放", SCALES),
                ("display", "显示后端", DISPLAYS), ("audio", "音频桥接", AUDIO),
                ("wallpaper", "开机壁纸", WALLPAPERS),
                ("gpu_mode", "宿主 GPU 档位", GPU_MODES),
            ):
                choose(key, label, choices)
            cfg["smp"] = input(f"vCPU 核心数 [默认 {cfg['smp']}] ").strip() or cfg["smp"]
            cfg["mem"] = input(f"内存（M 或 G） [默认 {cfg['mem']}] ").strip() or cfg["mem"]
        else:
            choose("t25_mode", "跑分模式", T25_MODES)
            choose("t25_accel", "加速器", ACCEL)
            cfg["action"] = "check" if cfg["check_only"] else "full"
            choose("action", "执行方式", ACTIONS)
            cfg["check_only"] = cfg["action"] == "check"
            if not cfg["check_only"]:
                default = cfg["t25_out"] or str(T25_ROOT / cfg["run_id"])
                cfg["t25_out"] = input(f"输出目录 [默认 {default}] ").strip() or default

    command, cwd, _ = build_command(cfg)
    print(format_command(command, cwd), flush=True)
    status = subprocess.call(command, cwd=cwd)
    if status == 73:
        print("当前有 QEMU 实例或另一个启动任务正在运行。", file=sys.stderr)
    return 128 - status if status < 0 else status


def host_qemu_count():
    try:
        result = subprocess.run(
            ["pgrep", "-c", "^qemu-system"], capture_output=True, text=True, timeout=1,
        )
        if result.returncode in (0, 1):
            return int(result.stdout.strip())
    except (OSError, ValueError, subprocess.TimeoutExpired):
        pass
    return None


STYLE = """
QWidget#root, QWidget#shell, QScrollArea {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #101c30, stop:0.62 #0a1221, stop:1 #10172a);
}
QScrollArea { border: none; }
QWidget { color: #e4edfa; font-size: 15px; }
QFrame#surface {
    background: #131f33;
    border: 1px solid #2a3b56;
    border-radius: 14px;
}
QLabel#title { color: #f4f8ff; font-size: 25px; font-weight: bold; }
QLabel#caption { color: #a3b6cf; font-size: 13px; }
QLabel#heading { color: #e2efff; font-weight: bold; }
QLabel#hint { color: #a0bfd9; font-size: 13px; }
QLabel#status { color: #9ee2d3; background: #142e36; border-radius: 10px;
    padding: 4px 9px; font-size: 13px; }
QLabel#status[warning="true"] { color: #ffd68b; background: #3a2b23; }
QPushButton { color: #e6effa; background: #1b2a42; border: 1px solid #314463;
    border-radius: 8px; padding: 6px 13px; }
QPushButton:hover, QComboBox:hover, QLineEdit:hover { border-color: #6c94bd; }
QPushButton:focus, QComboBox:focus, QLineEdit:focus { border-color: #a8c9ff; }
QPushButton#mode { text-align: left; font-size: 17px; font-weight: bold;
    padding: 8px 15px; }
QPushButton#choice { text-align: left; padding: 5px 10px; }
QPushButton:checked { color: #f5fbff; border-color: #60c6eb;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #15415c, stop:1 #223452); }
QPushButton#launch { background: #82dcf2; color: #092037;
    border-color: #a3edff; font-weight: bold; }
QPushButton#launch:hover { background: #a2e8fa; }
QPushButton#launch:focus { border-color: #ffffff; }
QPushButton:disabled, QPushButton#launch:disabled { color: #8394aa;
    background: #172337; border-color: #2b3a52; }
QLineEdit, QComboBox { background: #0d1728; border: 1px solid #344761;
    border-radius: 7px; padding: 4px 8px; min-height: 21px; }
QLineEdit:disabled { color: #8394aa; background: #172337; }
QComboBox QAbstractItemView { background: #152239; color: #e4edfa;
    selection-background-color: #215570; selection-color: white; }
QPlainTextEdit { background: #0a1525; color: #b9dbf5; border: 1px solid #2b405e;
    border-radius: 7px; padding: 4px 6px; }
QPlainTextEdit#preview { font-size: 12px; }
QProgressBar { color: #f4f8ff; background: #0d1728; border: 1px solid #344761;
    border-radius: 6px; text-align: center; min-height: 18px; }
QProgressBar::chunk { background: #23617e; border-radius: 5px; }
QMessageBox, QDialog#performanceResult { background: #131f33; }
QMessageBox QLabel { color: #e4edfa; background: transparent; }
QLabel#metric { color: #f4f8ff; font-size: 19px; font-weight: bold; }
QLabel#timingWarning { color: #ffd68b; background: #3a2b23; border-radius: 7px;
    padding: 6px 8px; font-size: 13px; }
QScrollBar:vertical { background: #132035; width: 10px; margin: 0; }
QScrollBar::handle:vertical { background: #455e7c; border-radius: 4px; min-height: 23px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: none; }
"""


def launch_gui(args):
    import codecs

    from PyQt5.QtCore import QProcess, Qt, QTimer, QUrl
    from PyQt5.QtGui import QCursor, QDesktopServices, QFont, QFontDatabase, QIcon, QTextCursor
    from PyQt5.QtWidgets import (
        QApplication, QButtonGroup, QComboBox, QDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
        QLineEdit, QMainWindow, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton,
        QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
    )

    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps)
    app = QApplication([sys.argv[0]])
    app.setStyle("Fusion")
    families = QFontDatabase().families()
    font = "方正黑体_GBK" if "方正黑体_GBK" in families else "Sans Serif"
    app.setFont(QFont(font, 11))
    icon = QIcon(str(Path(__file__).with_name("xk-icon.svg")))
    app.setWindowIcon(icon)
    app.setStyleSheet(STYLE)

    def label(text, role="heading"):
        widget = QLabel(text, objectName=role)
        widget.setTextFormat(Qt.PlainText)
        return widget

    def surface():
        panel = QFrame(objectName="surface")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(14, 8, 14, 8)
        layout.setSpacing(4)
        return panel, layout

    def options(parent, values, selected, changed, style="choice"):
        row = QHBoxLayout()
        row.setSpacing(8)
        group = QButtonGroup(parent)
        for value, title in values:
            button = QPushButton(title, objectName=style)
            button.setCheckable(True)
            button.setChecked(value == selected)
            button.setProperty("value", value)
            button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            row.addWidget(button)
            group.addButton(button)
        group.buttonClicked.connect(changed)
        return row, group

    def selection(group):
        return group.checkedButton().property("value")

    def combo(values, selected, changed):
        widget = QComboBox()
        for value, title in values:
            widget.addItem(title, value)
        widget.setCurrentIndex(widget.findData(selected))
        widget.currentIndexChanged.connect(changed)
        return widget

    def field(row, title, control, stretch=1):
        column = QVBoxLayout()
        column.setSpacing(3)
        caption = label(title, "caption")
        caption.setBuddy(control)
        column.addWidget(caption)
        column.addWidget(control)
        row.addLayout(column, stretch)

    class Launcher(QMainWindow):
        def __init__(self):
            super().__init__()
            self.run_id = args.run_id
            self.pin_cpu_override = args.pin_cpu
            self.proc = None
            self.stop_proc = None
            self.active_run = None
            self.invocation = None
            self.bench_out = None
            self.bench_dir = None
            self.result_data = None
            self.results_dialog = None
            self.setWindowTitle("Rust x-kernel 展示启动器")
            self.setMinimumSize(620, 420)
            screen = app.screenAt(QCursor.pos()) or app.primaryScreen()
            available = screen.availableGeometry()
            self.resize(min(1100, available.width() - 36), min(708, available.height() - 34))
            self.move(available.center() - self.rect().center())

            shell = QWidget(objectName="shell")
            shell_layout = QVBoxLayout(shell)
            shell_layout.setContentsMargins(0, 0, 0, 0)
            shell_layout.setSpacing(0)
            self.setCentralWidget(shell)
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            root = QWidget(objectName="root")
            scroll.setWidget(root)
            shell_layout.addWidget(scroll, 1)
            layout = QVBoxLayout(root)
            layout.setContentsMargins(18, 12, 18, 6)
            layout.setSpacing(7)

            header, header_layout = surface()
            top = QHBoxLayout()
            mark = QLabel()
            mark.setPixmap(icon.pixmap(41, 41))
            top.addWidget(mark)
            names = QVBoxLayout()
            names.setSpacing(1)
            names.addWidget(label("Rust x-kernel 展示启动器", "title"))
            names.addWidget(label("ARM64  ·  Linux", "caption"))
            top.addLayout(names, 1)
            self.host_status = label("", "status")
            top.addWidget(self.host_status)
            header_layout.addLayout(top)
            layout.addWidget(header)

            mode_row, self.mode = options(self, MODES, args.tab or args.mode, self.update_command, "mode")
            layout.addLayout(mode_row)
            self.niri_panel = self.niri_settings()
            self.t25_panel = self.t25_settings()
            layout.addWidget(self.niri_panel)
            layout.addWidget(self.t25_panel)

            console, console_layout = surface()
            self.command_panel = QWidget()
            command_layout = QVBoxLayout(self.command_panel)
            command_layout.setContentsMargins(0, 0, 0, 0)
            command_layout.setSpacing(4)
            toolbar = QHBoxLayout()
            toolbar.addWidget(label("启动命令"))
            toolbar.addStretch(1)
            self.copy = QPushButton("复制命令")
            self.copy.clicked.connect(self.copy_command)
            toolbar.addWidget(self.copy)
            command_layout.addLayout(toolbar)
            self.preview = self.text_box(74)
            self.preview.setObjectName("preview")
            command_layout.addWidget(self.preview)
            console_layout.addWidget(self.command_panel)
            console_layout.addWidget(label("运行日志", "caption"))
            self.log = self.text_box()
            self.log.setMinimumHeight(42)
            self.log.document().setMaximumBlockCount(1500)
            self.log.setPlaceholderText("启动后显示进程输出。")
            console_layout.addWidget(self.log, 1)
            layout.addWidget(console, 1)

            self.bench_panel = QWidget()
            progress_layout = QVBoxLayout(self.bench_panel)
            progress_layout.setContentsMargins(18, 5, 18, 4)
            self.bench_status = label("", "hint")
            self.progress = QProgressBar()
            self.progress.setRange(0, len(BENCHMARK_STAGES))
            self.progress.setFormat("已处理 %v/%m 个阶段")
            progress_layout.addWidget(self.bench_status)
            progress_layout.addWidget(self.progress)
            shell_layout.addWidget(self.bench_panel)
            self.bench_panel.hide()
            self.bench_timer = QTimer(self)
            self.bench_timer.timeout.connect(self.update_benchmark)
            self.bench_timer.setInterval(1000)

            actions = QHBoxLayout()
            actions.setContentsMargins(18, 3, 18, 9)
            self.state = label("等待启动", "hint")
            actions.addWidget(self.state, 1)
            self.results = QPushButton("查看跑分结果")
            self.results.clicked.connect(self.show_results)
            actions.addWidget(self.results)
            self.stop = QPushButton("停止虚拟机")
            self.stop.clicked.connect(self.stop_vm)
            actions.addWidget(self.stop)
            self.pin_cpu = QPushButton(objectName="pinCpu")
            self.pin_cpu.setCheckable(True)
            self.pin_cpu.clicked.connect(self.set_cpu_pinning)
            actions.addWidget(self.pin_cpu)
            self.start = QPushButton(objectName="launch")
            self.start.clicked.connect(self.start_run)
            actions.addWidget(self.start)
            shell_layout.addLayout(actions)

            self.update_command()
            self.refresh_status()
            self.timer = QTimer(self)
            self.timer.timeout.connect(self.refresh_status)
            self.timer.start(1000)

        def niri_settings(self):
            panel, layout = surface()
            layout.addWidget(label("分辨率"))
            row, self.preset = options(self, PRESETS, args.preset, self.update_command)
            layout.addLayout(row)

            layout.addWidget(label("启动刷新率  60 Hz", "hint"))

            row = QHBoxLayout()
            row.setSpacing(8)
            self.scale = combo(SCALES, args.niri_scale, self.update_command)
            self.display = combo(DISPLAYS, args.display, self.update_command)
            self.audio = combo(AUDIO, args.audio, self.update_command)
            self.smp = QLineEdit(str(args.smp))
            self.mem = QLineEdit(args.mem)
            self.smp.textChanged.connect(self.update_command)
            self.mem.textChanged.connect(self.update_command)
            field(row, "HiDPI 缩放", self.scale)
            field(row, "显示后端", self.display, 2)
            field(row, "音频桥接", self.audio)
            field(row, "vCPU 核心数", self.smp)
            field(row, "内存（M 或 G）", self.mem)
            layout.addLayout(row)
            row = QHBoxLayout()
            row.setSpacing(8)
            self.wallpaper = combo(WALLPAPERS, args.wallpaper, self.update_command)
            field(row, "开机壁纸", self.wallpaper)
            self.gpu_mode = combo(GPU_MODES, args.gpu_mode, self.update_command)
            self.gpu_mode.setToolTip("性能档仅在本次图形演示临时生效，实际档位显示在运行日志")
            field(row, "宿主 GPU 档位", self.gpu_mode)
            row.addStretch(1)
            layout.addLayout(row)
            return panel

        def t25_settings(self):
            panel, layout = surface()
            layout.addWidget(label("跑分模式"))
            row, self.t25_mode = options(self, T25_MODES, args.t25_mode, self.update_command)
            layout.addLayout(row)

            row = QHBoxLayout()
            row.setSpacing(8)
            self.accel = combo(ACCEL, args.t25_accel, self.update_command)
            self.action = combo(ACTIONS, "check" if args.check_only else "full", self.update_command)
            field(row, "加速器", self.accel)
            field(row, "执行方式", self.action)
            layout.addLayout(row)

            self.out = QLineEdit(args.t25_out or "")
            self.out.textChanged.connect(self.update_command)
            row = QHBoxLayout()
            field(row, "结果目录", self.out)
            layout.addLayout(row)
            layout.addWidget(label("完整跑分结果写入 /tmp/xk-finals-runs/ 下的子目录。", "hint"))
            return panel

        def text_box(self, height=None):
            widget = QPlainTextEdit()
            widget.setReadOnly(True)
            font = QFontDatabase.systemFont(QFontDatabase.FixedFont)
            font.setPixelSize(13)
            widget.setFont(font)
            if height:
                widget.setFixedHeight(height)
            return widget

        def set_cpu_pinning(self, enabled):
            self.pin_cpu_override = enabled
            self.update_command()

        def update_command(self, *_):
            mode = selection(self.mode)
            check = self.action.currentData() == "check"
            self.niri_panel.setVisible(mode == "niri")
            self.t25_panel.setVisible(mode == "t25")
            self.out.setEnabled(not check)
            self.out.setPlaceholderText(str(T25_ROOT / self.run_id))
            self.start.setText(
                "启动 Niri 桌面" if mode == "niri" else ("运行预检" if check else "启动决赛跑分")
            )
            cfg = dict(
                mode=mode, run_id=self.run_id, preset=selection(self.preset),
                quality=args.quality,
                niri_scale=self.scale.currentData(), display=self.display.currentData(),
                audio=self.audio.currentData(), mem=self.mem.text(), smp=self.smp.text(),
                wallpaper=self.wallpaper.currentData(),
                gpu_mode=self.gpu_mode.currentData(),
                t25_mode=selection(self.t25_mode), t25_accel=self.accel.currentData(),
                check_only=check, t25_out=self.out.text().strip(),
                pin_cpu=self.pin_cpu_override,
            )
            pin_supported = supports_cpu_pinning(cfg)
            pin_requested = pin_supported and cpu_pinning_requested(cfg)
            self.pin_cpu.setChecked(pin_requested)
            self.pin_cpu.setEnabled(pin_supported and self.proc is None)
            self.pin_cpu.setText("绑核 · 开" if pin_requested else "绑核 · 关")
            self.pin_cpu.setToolTip("启动时自动选择宿主 CPU" if pin_supported else "绑核适用于 KVM 完整启动")
            try:
                self.invocation = build_command(cfg)
                command, cwd, _ = self.invocation
                self.preview.setPlainText(format_command(command, cwd))
                if pin_requested:
                    if Path(command[2]).name == "taskset":
                        self.pin_cpu.setToolTip("启动时绑定宿主 CPU " + command[4])
                    else:
                        self.pin_cpu.setText("绑核 · 自动")
                        self.pin_cpu.setToolTip("当前使用宿主允许的 CPU 集合")
            except (ValueError, OSError, RuntimeError) as error:
                self.invocation = None
                self.preview.setPlainText(str(error))
            self.start.setEnabled(self.invocation is not None and self.proc is None)
            self.gpu_mode.setEnabled(self.proc is None)
            self.copy.setEnabled(self.invocation is not None)
            self.results.setVisible(mode == "t25" and self.result_data is not None)
            self.command_panel.setVisible(self.bench_out is None)
            self.bench_panel.setVisible(self.bench_out is not None or
                                        (mode == "t25" and self.result_data is not None))
            self.stop.setVisible(mode == "niri" or self.active_run is not None)

        def refresh_status(self):
            count = host_qemu_count()
            kvm = os.access("/dev/kvm", os.R_OK | os.W_OK)
            gpu = os.access(RENDER_NODE, os.R_OK | os.W_OK)
            qemu = f"QEMU {count}" if count is not None else "QEMU 状态未知"
            warning = not kvm or not gpu or count != 0
            self.host_status.setText(
                f"KVM {'就绪' if kvm else '不可用'}  ·  VirGL {'就绪' if gpu else '不可用'}  ·  {qemu}"
            )
            if self.host_status.property("warning") != warning:
                self.host_status.setProperty("warning", warning)
                self.host_status.style().unpolish(self.host_status)
                self.host_status.style().polish(self.host_status)
            self.stop.setEnabled(
                self.stop_proc is None and self.active_run is not None
                and (self.active_run / "qmp.sock").is_socket()
            )

        def copy_command(self):
            app.clipboard().setText(self.preview.toPlainText())
            if self.proc is None:
                self.state.setText("命令已复制")

        def start_run(self):
            if self.proc is not None:
                return
            self.update_command()
            if self.invocation is None:
                return
            command, cwd, run_dir = self.invocation
            is_benchmark = command[1] == "--guard-t25" and run_dir is not None
            self.active_run = run_dir if command[1] == "--guard-niri" else None
            self.bench_out = run_dir if is_benchmark else None
            self.log.clear()
            if is_benchmark:
                if self.results_dialog is not None:
                    self.results_dialog.close()
                self.result_data = None
                self.bench_dir = None
                self.bench_started = self.last_log_at = time.monotonic()
                self.bench_stage = "preflight"
                self.bench_pending = ""
                self.bench_variant = (
                    "Fast2D" if "--fast-2d" in command else "Standard", self.accel.currentData().upper()
                )
                self.progress.setValue(0)
                self.command_panel.hide()
                self.results.hide()
                self.bench_panel.show()
                self.log.setMinimumHeight(160)
                self.append_log("已请求启动决赛跑分\n")
                self.update_benchmark()
                self.bench_timer.start()
            self.proc = QProcess(self)
            self.proc.setWorkingDirectory(str(cwd))
            self.proc.setProcessChannelMode(QProcess.MergedChannels)
            self.decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
            self.proc.readyReadStandardOutput.connect(self.read_output)
            self.proc.finished.connect(self.finished)
            self.proc.errorOccurred.connect(self.process_error)
            self.start.setEnabled(False)
            self.pin_cpu.setEnabled(False)
            self.gpu_mode.setEnabled(False)
            self.state.setText("运行中")
            self.proc.start(command[0], command[1:])

        def read_output(self, final=False):
            data = self.decoder.decode(bytes(self.proc.readAllStandardOutput()), final=final)
            if self.bench_out is None:
                self.append_log(data)
                return
            lines = (self.bench_pending + data).split("\n")
            self.bench_pending = "" if final else lines.pop()
            for line in lines:
                self.benchmark_line(line.rstrip("\r"))

        def append_log(self, data):
            if not data:
                return
            self.log.moveCursor(QTextCursor.End)
            self.log.insertPlainText(data)
            self.log.ensureCursorVisible()

        def benchmark_line(self, line):
            if not line:
                return
            self.last_log_at = time.monotonic()
            if line.startswith("XK_PROGRESS "):
                stage = line.split(" ", 1)[1]
                if stage in BENCHMARK_STAGES:
                    step = list(BENCHMARK_STAGES).index(stage)
                    if step >= self.progress.value():
                        self.bench_stage = stage
                        self.progress.setValue(step)
                        self.append_log(f"阶段 {step + 1}/{len(BENCHMARK_STAGES)} · "
                                        f"{BENCHMARK_STAGES[stage]}\n")
                        self.update_benchmark()
                    return
            if line.startswith("XK_RUN_DIR "):
                try:
                    path = Path(json.loads(line.split(" ", 1)[1])).resolve()
                    if path.is_dir() and path.parent == self.bench_out:
                        self.bench_dir = path
                        self.append_log(f"本次结果目录 {path}\n")
                        return
                except (TypeError, ValueError, OSError, RuntimeError):
                    pass
            self.append_log(line + "\n")

        def update_benchmark(self):
            now = time.monotonic()
            elapsed = int(now - self.bench_started)
            minutes, seconds = divmod(elapsed, 60)
            phase = BENCHMARK_STAGES[self.bench_stage]
            self.bench_status.setText(f"{phase}  ·  已用时 {minutes:02d}:{seconds:02d}")
            if now - self.last_log_at >= 8:
                self.append_log(f"[{minutes:02d}:{seconds:02d}] {phase} · 等待阶段输出\n")
                self.last_log_at = now

        def finished(self, code, status):
            self.read_output(final=True)
            if self.bench_out is not None:
                self.complete_benchmark(code, status)
            elif status == QProcess.CrashExit:
                self.state.setText("启动进程异常退出")
            elif code == 73:
                self.state.setText("QEMU 或其他启动任务正在运行")
            else:
                self.state.setText(f"进程已结束 · 退出码 {code}")
            self.reset_run()

        def process_error(self, error):
            if error == QProcess.FailedToStart:
                self.log.appendPlainText(self.proc.errorString())
                if self.bench_out is not None:
                    self.complete_benchmark(None, QProcess.CrashExit)
                else:
                    self.state.setText("无法启动进程")
                self.reset_run()

        def complete_benchmark(self, code, status):
            self.bench_timer.stop()
            report = {}
            prompt_timeout = False
            if self.bench_dir is not None:
                try:
                    path = self.bench_dir / "acceptance.json"
                    data = json.loads(path.read_text(encoding="utf-8"))
                    if isinstance(data, dict) and data.get("run_id") == self.bench_dir.name:
                        report = data
                except (OSError, ValueError):
                    pass
                boot_ready = self.bench_dir / "measure/probes" / self.bench_dir.name / "boot-ready.txt"
                try:
                    prompt_timeout = boot_ready.read_text(encoding="utf-8").strip() == "NO_PROMPT"
                except OSError:
                    pass
            passed = status == QProcess.NormalExit and code == 0 and report.get("verdict") == "PASS"
            if passed:
                title = "校验通过 · 首帧异常" if prompt_timeout else "跑分通过"
                self.progress.setValue(len(BENCHMARK_STAGES))
            elif report.get("verdict") == "FAIL":
                title = "跑分未通过"
            elif code == 73:
                title = "已有 QEMU 或其他启动任务正在运行"
            else:
                title = "跑分未生成有效报告"
            self.bench_status.setText(title)
            self.state.setText(title)
            self.result_data = (title, code, report, self.bench_dir, self.bench_variant, prompt_timeout)
            QTimer.singleShot(0, self.show_results)

        def show_results(self):
            if self.result_data is None:
                return
            if self.results_dialog is not None:
                self.results_dialog.raise_()
                self.results_dialog.activateWindow()
                return
            title, code, report, directory, variant, prompt_timeout = self.result_data
            dialog = QDialog(self, objectName="performanceResult")
            dialog.setAttribute(Qt.WA_DeleteOnClose)
            dialog.setWindowTitle("决赛跑分结果")
            dialog.resize(590, 350)
            layout = QVBoxLayout(dialog)
            layout.setContentsMargins(18, 14, 18, 14)
            layout.addWidget(label(title, "title"))
            checks = report.get("checks", {})
            check_text = f"  ·  校验 {sum(value is True for value in checks.values())}/{len(checks)}" if checks else ""
            layout.addWidget(label(f"{variant[0]}  ·  {variant[1]}{check_text}", "caption"))
            if prompt_timeout:
                warning = label("本轮未及时收到串口启动提示。启动至首帧包含这段等待，仅供排查。", "timingWarning")
                warning.setWordWrap(True)
                layout.addWidget(warning)
            if report:
                metrics = report.get("metrics", {})
                values = (
                    ("启动至首帧", metrics.get("first_frame_s"), 1, "s"),
                    ("页面加载", metrics.get("page_load_ms"), 1, "ms"),
                    ("渲染进程创建", metrics.get("renderer_create_s"), 1, "s"),
                    ("PSS 峰值", metrics.get("peak_pss_kb"), 1024, "MiB"),
                    ("客机内存峰值", report.get("memory_gate", {}).get("peak_used_bytes"), 1024**3, "GiB"),
                    ("QMP 关机", report.get("shutdown", {}).get("shutdown_s"), 1, "s"),
                )
                grid = QGridLayout()
                grid.setSpacing(8)
                for i, (name, value, divisor, unit) in enumerate(values):
                    card, card_layout = surface()
                    card_layout.addWidget(label(name, "caption"))
                    measured = type(value) in (float, int) and math.isfinite(value) and value > 0
                    card_layout.addWidget(label(f"{value / divisor:.3f} {unit}" if measured else "—", "metric"))
                    grid.addWidget(card, i // 3, i % 3)
                layout.addLayout(grid)
                layout.addWidget(label("启动至首帧从启动 QEMU 计到页面首次内容绘制。", "hint"))
                failed = ", ".join(key for key, value in checks.items() if value is not True)
                if failed:
                    failure = label("未通过的校验 · " + failed, "hint")
                    failure.setWordWrap(True)
                    layout.addWidget(failure)
            else:
                layout.addWidget(label(f"退出码 {code if code is not None else '—'}  ·  详情见运行日志", "hint"))
            if directory is not None:
                path_label = label(str(directory / "acceptance.json" if report else directory), "caption")
                path_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
                path_label.setWordWrap(True)
                layout.addWidget(path_label)
            layout.addStretch(1)
            buttons = QHBoxLayout()
            buttons.addStretch(1)
            if directory is not None:
                open_result = QPushButton("打开结果目录")
                open_result.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(directory))))
                buttons.addWidget(open_result)
            back = QPushButton("返回日志", objectName="launch")
            back.clicked.connect(dialog.close)
            buttons.addWidget(back)
            layout.addLayout(buttons)
            self.results_dialog = dialog
            dialog.finished.connect(lambda _: setattr(self, "results_dialog", None))
            dialog.show()

        def reset_run(self):
            self.proc.deleteLater()
            self.proc = None
            self.active_run = None
            self.bench_out = None
            self.log.setMinimumHeight(42)
            self.run_id = new_run_id()
            self.update_command()
            self.refresh_status()

        def stop_vm(self):
            self.stop_proc = QProcess(self)
            self.stop_proc.setProcessChannelMode(QProcess.MergedChannels)
            self.stop_proc.finished.connect(self.stop_finished)
            self.stop_proc.errorOccurred.connect(self.stop_error)
            self.stop_proc.start("python3", ["-B", str(NIRI_RUNNER), "qmp",
                                             "--run-dir", str(self.active_run), "quit"])
            self.state.setText("正在通过 QMP 关闭虚拟机")
            self.refresh_status()

        def stop_finished(self, code, _status):
            if code:
                self.log.appendPlainText(bytes(self.stop_proc.readAllStandardOutput()).decode(
                    "utf-8", errors="replace"))
                if self.proc is not None:
                    self.state.setText("QMP 停止失败")
            self.release_stop()

        def stop_error(self, error):
            if error == QProcess.FailedToStart:
                self.log.appendPlainText(self.stop_proc.errorString())
                self.state.setText("无法执行 QMP 停止命令")
                self.release_stop()

        def release_stop(self):
            self.stop_proc.deleteLater()
            self.stop_proc = None
            self.refresh_status()

        def closeEvent(self, event):
            if self.proc is not None:
                event.ignore()
                message = QMessageBox(self)
                if self.bench_out is not None:
                    message.setWindowTitle("决赛跑分正在进行")
                    message.setText("跑分完成后可查看性能结果并关闭启动器。")
                    message.addButton("返回跑分", QMessageBox.AcceptRole)
                else:
                    message.setWindowTitle("启动任务运行中")
                    message.setText("请先停止虚拟机或等待当前任务结束。")
                    message.addButton("返回", QMessageBox.AcceptRole)
                message.setIcon(QMessageBox.Information)
                message.exec_()
            else:
                event.accept()

    window = Launcher()
    window.show()
    if not args.screenshot:
        return app.exec_()

    outcome = 1

    def capture():
        nonlocal outcome
        path = Path(args.screenshot)
        path.parent.mkdir(parents=True, exist_ok=True)
        grab = window.grab()
        if grab.save(str(path), "PNG"):
            print(f"SCREENSHOT_SAVED={path} ({grab.width()}x{grab.height()}, {app.platformName()}, {font})")
            outcome = 0
        else:
            print(f"Cannot save screenshot: {path}", file=sys.stderr)
        app.quit()

    QTimer.singleShot(200, capture)
    app.exec_()
    return outcome


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=tuple(dict(MODES)), default="niri")
    parser.add_argument("--preset", choices=tuple(dict(PRESETS)), type=str.lower, default="1080p")
    parser.add_argument("--hz", choices=("60",), default="60")
    parser.add_argument("--quality", choices=QUALITY, default="perf")
    parser.add_argument("--gpu-mode", choices=tuple(dict(GPU_MODES)), default="system",
                        help="Host GPU policy for Niri")
    parser.add_argument("--niri-scale", choices=tuple(dict(SCALES)), default="auto")
    parser.add_argument("--display", choices=("gtk", "gl=es", "gtk,gl=es", "egl-headless"),
                        default="gtk,gl=es", help="GTK uses OpenGL ES; gtk and gl=es are aliases")
    parser.add_argument("--audio", choices=tuple(dict(AUDIO)), default="auto")
    parser.add_argument("--wallpaper", choices=tuple(dict(WALLPAPERS)), default="starry")
    parser.add_argument("--smp", type=int, default=4, help="Number of vCPUs for the Niri demo")
    parser.add_argument("--mem", type=str.upper, default="4G", help="RAM for the Niri demo, e.g. 6G or 6144M")
    parser.add_argument("--t25-mode", choices=tuple(dict(T25_MODES)), default="fast2d")
    parser.add_argument("--t25-accel", choices=tuple(dict(ACCEL)), type=str.lower, default="kvm")
    parser.add_argument("--check-only", action="store_true", help="T25 package and accelerator preflight")
    pin = parser.add_mutually_exclusive_group()
    pin.add_argument("--pin-cpu", dest="pin_cpu", action="store_true", default=None,
                     help="Select host CPUs automatically before a full KVM launch")
    pin.add_argument("--no-pin-cpu", dest="pin_cpu", action="store_false",
                     help="Use the launcher's existing CPU affinity")
    parser.add_argument("--out", "--t25-out", dest="t25_out", help="T25 output under /tmp/xk-finals-runs/")
    parser.add_argument("--run-id", help="Run directory ID used by the command preview and execution")
    parser.add_argument("--tab", choices=tuple(dict(MODES)), help="Initial GUI tab")
    entry = parser.add_mutually_exclusive_group()
    entry.add_argument("--dry-run", action="store_true", help="Print the exact launch command")
    entry.add_argument("--cli", action="store_true", help="Interactive terminal menu")
    entry.add_argument("--run-cli", action="store_true", help="Run directly with the supplied flags")
    entry.add_argument("--screenshot", metavar="PNG", help="Save the selected GUI tab")
    args = parser.parse_args()
    if args.run_id is None:
        args.run_id = new_run_id()
    elif (not args.run_id.isascii() or not args.run_id.replace("-", "").replace("_", "").isalnum()
          or len(args.run_id) > 50):
        parser.error("--run-id must contain 1–50 ASCII letters, digits, hyphens or underscores")
    if args.display in ("gtk", "gl=es"):
        args.display = "gtk,gl=es"

    try:
        if args.dry_run:
            command, cwd, _ = build_command(vars(args))
            print(format_command(command, cwd))
            return 0
        if args.cli or args.run_cli:
            return run_cli(vars(args), args.cli)
        if not any(os.environ.get(key) for key in ("DISPLAY", "WAYLAND_DISPLAY", "QT_QPA_PLATFORM")):
            if args.screenshot:
                os.environ["QT_QPA_PLATFORM"] = "offscreen"
            elif sys.stdin.isatty():
                return run_cli(vars(args), True)
            else:
                parser.error("No graphical session; use --run-cli, --cli or --screenshot")
        return launch_gui(args)
    except EOFError:
        print("终端输入已结束。", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130
    except (ValueError, OSError, ImportError, RuntimeError) as error:
        print(error, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

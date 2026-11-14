"""Patch run_formal_vm.py: Pillow interpreter, 1 s frame series, page-frame proof."""
import pathlib

p = pathlib.Path(__file__).with_name("run_formal_vm.py")
s = p.read_text(encoding="utf-8")

# 1) Pillow interpreter resolution before REPO is defined.
marker = 'REPO = pathlib.Path(r"D:'
i = s.index(marker)
head, tail = s[:i], s[i:]

helper = '''def _pillow_python():
    """Pick an interpreter that can actually import Pillow.

    The Windows ``py`` launcher honours the ``#!/usr/bin/env python3`` shebang
    in host/screen_stats.py and can therefore land on an interpreter without
    Pillow, which silently removes the first-frame metric.  Resolve once and
    fail loudly instead.
    """
    cands = [["py", "-3.12"], [sys.executable],
             [r"C:\\Users\\a\\AppData\\Local\\Programs\\Python\\Python312\\python.exe"]]
    for c in cands:
        try:
            r = subprocess.run(c + ["-c", "import PIL, sys; print(sys.executable)"],
                               capture_output=True, text=True, timeout=20)
            if r.returncode == 0 and r.stdout.strip():
                return c, r.stdout.strip()
        except Exception:
            continue
    raise SystemExit("no Python with Pillow: first-frame metric cannot be measured")


PY_CMD, PY_EXE = _pillow_python()

'''
s = head + helper + tail

# 2) environment fingerprint additions
assert s.count('    "trace_default": "OFF",\n}') == 1
s = s.replace('    "trace_default": "OFF",\n}',
              '    "trace_default": "OFF",\n'
              '    "frame_python": PY_EXE,\n'
              '    "frame_interval_s": 1.0,\n}', 1)

# 3) replace the frame watcher
start = s.index("def qmp_watch():")
end = s.index('try:\n    stdout = (OUT / "qemu.stdout.log").open("wb")')
new_fn = pathlib.Path(__file__).with_name("frame_block.py").read_text(encoding="utf-8")
s = s[:start] + new_fn + s[end:]

# 4) analyse after the run
assert s.count('    (OUT / "console.log").write_bytes(bytes(console))') == 1
s = s.replace('    (OUT / "console.log").write_bytes(bytes(console))',
              '    (OUT / "console.log").write_bytes(bytes(console))\n\n'
              'frame_result.update(analyse_frames())', 1)

# 5) explicit stop reason
assert s.count('    "qemu_exit_code": exit_code,') == 1
s = s.replace('    "qemu_exit_code": exit_code,',
              '    "qemu_exit_code": exit_code,\n'
              '    "qemu_stop": "runner_terminate_after_RENDERER_RUN_END",', 1)

p.write_bytes(s.encode("utf-8"))
print("patched", len(s))

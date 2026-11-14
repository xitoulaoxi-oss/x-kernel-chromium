"""Task book 09 VM runner.

MODE=pss        : trace-OFF candidate + PSS split probe (ALL13_END)
MODE=regression : same kernel, trace explicitly ON + slice-11 probe (ALL12_END)
"""
import datetime
import functools
import hashlib
import http.server
import json
import pathlib
import re
import shutil
import socket
import subprocess
import sys
import threading
import time

REPO = pathlib.Path(r"D:\x-kernel-dsh-bridge\submission\for github")
T01 = pathlib.Path(sys.argv[1])
VM = sys.argv[2] if len(sys.argv) > 2 else "guest-p1"
MODE = sys.argv[3] if len(sys.argv) > 3 else "pss"
OUT = T01 / VM
STAGE = OUT / "stage"
OUT.mkdir(parents=True, exist_ok=True)
STAGE.mkdir(parents=True, exist_ok=True)
NOW = datetime.datetime.now(datetime.timezone.utc).isoformat()

BIN = REPO / "artifacts/xk-pss-slice-12.bin"
DISK = pathlib.Path(r"D:\x-kernel-dsh-bridge\delivered\agentos-disk.img")
QEMU = pathlib.Path(r"C:\Program Files\qemu\qemu-system-aarch64.exe")
if not QEMU.is_file():
    QEMU = pathlib.Path(shutil.which("qemu-system-aarch64") or "qemu-system-aarch64")

if MODE == "pss":
    PROBE, DRIVER = "xkroll12_test", "rollall-test13.sh"
    END = "ALL13_END"
else:
    PROBE, DRIVER = "xkroll11e_test", "rollall-test12e.sh"
    END = "ALL12_END"

for src, name in ((REPO / "guest" / PROBE, PROBE),
                  (REPO / "guest" / DRIVER, DRIVER)):
    shutil.copy2(src, STAGE / name)


def sha(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


SERIAL_PORT, QMP_PORT, HTTP_PORT = free_port(), free_port(), free_port()
handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(STAGE))
httpd = http.server.ThreadingHTTPServer(("0.0.0.0", HTTP_PORT), handler)
threading.Thread(target=httpd.serve_forever, daemon=True).start()

cmd = [
    str(QEMU), "-M", "virt", "-cpu", "cortex-a72", "-m", "4G", "-smp", "4",
    "-accel", "tcg", "-kernel", str(BIN),
    "-drive", "id=disk0,if=none,format=raw,file=" + str(DISK),
    "-device", "virtio-blk-pci,drive=disk0", "-device", "virtio-gpu-pci",
    "-vga", "none", "-device", "virtio-keyboard-pci", "-device", "virtio-mouse-pci",
    "-netdev", "user,id=net0", "-device", "virtio-net-pci,netdev=net0",
    "-serial", f"tcp:127.0.0.1:{SERIAL_PORT},server=on,wait=off",
    "-qmp", f"tcp:127.0.0.1:{QMP_PORT},server=on,wait=off",
    "-monitor", "none", "-display", "none", "-no-reboot", "-snapshot",
]
(OUT / "qemu-cmd.txt").write_text(" ".join(cmd) + "\n", encoding="utf-8")

console = bytearray()
proc = None
sock = None
started = time.time()
try:
    stdout = (OUT / "qemu.stdout.log").open("wb")
    stderr = (OUT / "qemu.stderr.log").open("wb")
    proc = subprocess.Popen(cmd, stdout=stdout, stderr=stderr)
    (OUT / "qemu-owner.json").write_text(json.dumps(
        {"pid": proc.pid, "started_utc": NOW, "executable": str(QEMU)}, indent=2) + "\n",
        encoding="utf-8")
    deadline = time.time() + 90
    while time.time() < deadline:
        try:
            sock = socket.create_connection(("127.0.0.1", SERIAL_PORT), timeout=2)
            break
        except OSError:
            time.sleep(0.5)
    if sock is None:
        raise RuntimeError("serial socket never came up")
    sock.settimeout(0.3)

    def pump(seconds, until=None):
        end = time.time() + seconds
        pattern = re.compile(until) if until else None
        while time.time() < end:
            try:
                chunk = sock.recv(8192)
                if chunk:
                    console.extend(chunk)
            except socket.timeout:
                pass
            if pattern and pattern.search(console.decode("utf-8", "replace")):
                return True
        return False

    ready = pump(180, r"kylin-x:.*[#$]")
    (OUT / "boot-ready.txt").write_text(("READY\n" if ready else "NO_PROMPT\n"), encoding="utf-8")

    pre = [
        "cat /proc/self/xk-mapcount | head -1",
        "cat /proc/self/xk-trace-on",
        "cat /proc/self/smaps_rollup",
    ]
    if MODE == "regression":
        pre.insert(0, "echo 1 > /proc/self/xk-trace-on")
        pre.append("cat /proc/self/xk-trace-on")
    commands = pre + [
        f"wget -q -O /tmp/xk-{PROBE} http://10.0.2.2:{HTTP_PORT}/{PROBE} && sha256sum /tmp/xk-{PROBE}",
        f"chmod +x /tmp/xk-{PROBE} && test -x /tmp/xk-{PROBE} && echo PROBE_EXEC_OK",
        f"wget -q -O /tmp/xk-{DRIVER} http://10.0.2.2:{HTTP_PORT}/{DRIVER} && sha256sum /tmp/xk-{DRIVER}",
        f"sh /tmp/xk-{DRIVER}",
    ]
    for c in commands[:-1]:
        sock.sendall((c + "\n").encode())
        pump(20, r"kylin-x:.*[#$]")
    sock.sendall((commands[-1] + "\n").encode())
    finished = pump(300, END)
    (OUT / "driver-finished.txt").write_text(
        (END + "\n" if finished else "DRIVER_TIMEOUT\n"), encoding="utf-8")
finally:
    if sock:
        try:
            sock.close()
        except OSError:
            pass
    if proc:
        try:
            proc.terminate()
            proc.wait(timeout=15)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
    try:
        httpd.shutdown()
    except Exception:
        pass
    (OUT / "console.log").write_bytes(bytes(console))

text = console.decode("utf-8", "replace")
checks = re.findall(r"CHK (\S+) (PASS|FAIL)", text)
fails = [n for n, v in checks if v == "FAIL"]
stages = re.findall(r"(PSS12_STAGE[^\n]*)", text)
trace_state = re.findall(r"trace_enabled=(\d+)", text)
rollup = re.findall(r"(?:Rss:|Pss:|Shared_Clean:|Private_Clean:|XkCountMissing:)[^\n]*", text)
child = re.findall(r"(PSS12_CHILD[^\n]*)", text)
sub = re.findall(r"trace seq=\d+ path=\d+ va=0x[0-9a-f]+ pfn=\d+ before=\d+ after=\d+[^\n]*", text)

doc = {
    "schema": "xk-20261111-pss-probe-runtime/1",
    "generated_utc": NOW,
    "mode": MODE,
    "vm": VM,
    "kernel_sha256": sha(BIN),
    "probe_sha256": sha(REPO / "guest" / PROBE),
    "driver_sha256": sha(REPO / "guest" / DRIVER),
    "boot_ready": (OUT / "boot-ready.txt").read_text(encoding="utf-8").strip(),
    "driver_end": (OUT / "driver-finished.txt").read_text(encoding="utf-8").strip(),
    "checks": [{"name": n, "result": v} for n, v in checks],
    "failed_checks": fails,
    "pss_stages": stages,
    "pss_child": child,
    "trace_state_lines": trace_state,
    "rollup_lines": rollup[:20],
    "trace_events_seen": len(sub),
    "verdict": "PROBE_ALL_CHECKS_PASS" if checks and not fails else "PROBE_PARTIAL",
}
(OUT / "probe-runtime.json").write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
(OUT / "round-report.md").write_text(f"""# 任务书 09 · {VM}（{MODE}）

- 时间：{NOW}
- 候选：`xk-pss-slice-12.bin` SHA-256 `{sha(BIN)}`
- 模式：{MODE}（结束标记 {END}）
- 磁盘：`-snapshot`，原镜像未写入；端口 {SERIAL_PORT}/{QMP_PORT}/{HTTP_PORT}

## 结果

- 启动提示符：{doc['boot_ready']}；驱动：{doc['driver_end']}
- CHK {len(checks)} 项，FAIL {len(fails)} 项 {fails}
- trace 状态行：{trace_state}
- PSS 阶段：{len(stages)} 条；轨迹事件 {len(sub)} 条

## 边界

本场只验证 PSS 分摊能力与观测开关，不启动正式三臂批次，不计入正式 15 个有效样本。
""", encoding="utf-8")

print(json.dumps({
    "vm": VM, "mode": MODE, "checks": len(checks), "fails": fails,
    "driver_end": doc["driver_end"], "trace": trace_state,
    "stages": len(stages), "elapsed_s": round(time.time() - started, 1),
}, ensure_ascii=False))

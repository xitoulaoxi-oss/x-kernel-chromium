"""Task book 10 VM runner.

MODE=smoke       : full graphical session, CDP client, forged marker, memory sampler
MODE=no_renderer : bare VM without Chromium (negative case)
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
import uuid

REPO = pathlib.Path(r"D:\x-kernel-dsh-bridge\submission\for github")
T01 = pathlib.Path(sys.argv[1])
VM = sys.argv[2] if len(sys.argv) > 2 else "guest-s1"
MODE = sys.argv[3] if len(sys.argv) > 3 else "smoke"
OUT = T01 / VM
STAGE = OUT / "stage"
OUT.mkdir(parents=True, exist_ok=True)
STAGE.mkdir(parents=True, exist_ok=True)
NOW = datetime.datetime.now(datetime.timezone.utc).isoformat()
NONCE = "xk13-" + uuid.uuid4().hex[:12]

BIN = REPO / "artifacts/xk-pss-slice-12.bin"
DISK = pathlib.Path(r"D:\x-kernel-dsh-bridge\delivered\agentos-disk.img")
QEMU = pathlib.Path(r"C:\Program Files\qemu\qemu-system-aarch64.exe")
if not QEMU.is_file():
    QEMU = pathlib.Path(shutil.which("qemu-system-aarch64") or "qemu-system-aarch64")
R = REPO / "build/20261111/renderer"


def sha(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


SERIAL_PORT, QMP_PORT, HTTP_PORT = free_port(), free_port(), free_port()

if MODE == "smoke":
    files = [
        (REPO / "pages/index.html", "index.html"),
        (REPO / "guest/cdp-policy.sh", "cdp-policy.sh"),
        (REPO / "guest/x1-input.sh", "x1-input.sh"),
        (REPO / "guest/x2-xorg.sh", "x2-xorg.sh"),
        (REPO / "guest/y3-jwm-stock.sh", "y3-jwm-stock.sh"),
        (R / "xk-net-t0.sh", "xk-net-t0.sh"),
        (R / "xk-x4-cdp13.sh", "xk-x4-cdp13.sh"),
        (R / "xk-mem13.sh", "xk-mem13.sh"),
        (R / "xk-main13.sh", "xk-main13.sh"),
        (REPO / "build/20261111/browser/xk-pss-sample12.sh", "xk-pss-sample12.sh"),
        (REPO / "guest/xkcdp13", "xkcdp13"),
    ]
    END = "RENDERER_RUN_END"
    DRIVER = "xk-main13.sh"
else:
    files = [(R / "xk-negative13.sh", "xk-negative13.sh")]
    END = "NEG_END"
    DRIVER = "xk-negative13.sh"

for src, name in files:
    data = src.read_bytes()
    if name == "xk-main13.sh":
        data = (data.replace(b"PORT_TOKEN", str(HTTP_PORT).encode())
                    .replace(b"NONCE_TOKEN", NONCE.encode()))
    (STAGE / name).write_bytes(data)
(STAGE / "serve-manifest.json").write_text(json.dumps(
    {"nonce": NONCE, "mode": MODE,
     "files": [{"name": n, "sha256": sha(STAGE / n)} for _, n in files]}, indent=2) + "\n",
    encoding="utf-8")
(OUT / "run-state.json").write_text(json.dumps(
    {"vm": VM, "mode": MODE, "nonce": NONCE, "kernel_sha256": sha(BIN),
     "started_utc": NOW, "arm": "before"}, indent=2) + "\n", encoding="utf-8")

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
    commands = [
        "cat /proc/self/xk-trace-on",
        f"wget -q -O /tmp/xk-{DRIVER} http://10.0.2.2:{HTTP_PORT}/{DRIVER} && sha256sum /tmp/xk-{DRIVER}",
        f"sh /tmp/xk-{DRIVER}",
    ]
    for c in commands[:-1]:
        sock.sendall((c + "\n").encode())
        pump(20, r"kylin-x:.*[#$]")
    sock.sendall((commands[-1] + "\n").encode())
    finished = pump(600 if MODE == "smoke" else 120, END)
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
facts = re.findall(r"(CDP_FACTS[^\n]*)", text)
ready_lines = re.findall(r"(XK_RENDERER_READY[^\n]*)", text)
blocks = re.findall(r"(CDP_BLOCK[^\n]*)", text)
diags = re.findall(r"(CDP_DIAG[^\n]*)", text)
t0 = re.findall(r"NET_T0 ([\d.]+) ARM=(\w+)", text)
pss = re.findall(r"(PSS_ROUND[^\n]*)", text)
mem_rows = re.findall(r"^\d+\.\d+(?: \d+){11}\r?$", text, re.M)

doc = {
    "schema": "xk-20261111-slice13-run/1", "generated_utc": NOW,
    "vm": VM, "mode": MODE, "nonce": NONCE, "kernel_sha256": sha(BIN),
    "boot_ready": (OUT / "boot-ready.txt").read_text(encoding="utf-8").strip(),
    "driver_end": (OUT / "driver-finished.txt").read_text(encoding="utf-8").strip(),
    "cdp_facts": facts, "ready_lines": ready_lines, "cdp_blocks": blocks,
    "cdp_diags": diags[-12:], "net_t0": t0,
    "pss_rounds": len(pss), "mem_rows": len(mem_rows),
    "trace_state": re.findall(r"trace_enabled=(\d+)", text),
    "elapsed_s": round(time.time() - started, 1),
}
(OUT / "run-summary.json").write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({
    "vm": VM, "mode": MODE, "nonce": NONCE, "driver_end": doc["driver_end"],
    "facts": len(facts), "ready": len(ready_lines), "blocks": blocks,
    "diags": diags[-3:], "t0": t0, "pss_rounds": len(pss),
    "mem_rows": len(mem_rows), "elapsed_s": doc["elapsed_s"],
}, ensure_ascii=False))

"""Task book 09 step 6: ONE engineering smoke with a real graphical session.

Launches Xorg/JWM/Chromium inside the same trace-OFF kernel and sums Pss over
the Chromium tree + window system. Not a formal three-arm sample.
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
VM = sys.argv[2] if len(sys.argv) > 2 else "guest-p4"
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
BROWSER = REPO / "build/20261111/browser"


def sha(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


SERIAL_PORT, QMP_PORT, HTTP_PORT = free_port(), free_port(), free_port()

files = [
    (REPO / "pages/index.html", "index.html"),
    (REPO / "guest/x1-input.sh", "x1-input.sh"),
    (REPO / "guest/x2-xorg.sh", "x2-xorg.sh"),
    (REPO / "guest/y3-jwm-stock.sh", "y3-jwm-stock.sh"),
]
for n in ("xk-x4-renderer12.sh", "xk-renderer-wrap12.sh",
          "xk-pss-sample12.sh", "xk-browser12.sh"):
    files.append((BROWSER / n, n))
for src, name in files:
    data = src.read_bytes()
    if name == "xk-browser12.sh":
        data = data.replace(b"PORT_TOKEN", str(HTTP_PORT).encode())
    (STAGE / name).write_bytes(data)
(STAGE / "serve-manifest.json").write_text(json.dumps(
    {"files": [{"name": n, "sha256": sha(STAGE / n)} for _, n in files]}, indent=2) + "\n",
    encoding="utf-8")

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
        f"wget -q -O /tmp/xk-browser12.sh http://10.0.2.2:{HTTP_PORT}/xk-browser12.sh && sha256sum /tmp/xk-browser12.sh",
        "sh /tmp/xk-browser12.sh",
    ]
    for c in commands[:-1]:
        sock.sendall((c + "\n").encode())
        pump(20, r"kylin-x:.*[#$]")
    sock.sendall((commands[-1] + "\n").encode())
    finished = pump(600, r"PSS_CAP_END")
    (OUT / "driver-finished.txt").write_text(
        ("PSS_CAP_END\n" if finished else "DRIVER_TIMEOUT\n"), encoding="utf-8")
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
rounds = re.findall(r"(PSS_ROUND[^\n]*)", text)
members = re.findall(r"(PSS_MEMBER[^\n]*)", text)
peak = re.findall(r"PSS_PEAK peak_pss_kb=(\d+)", text)
arm = re.findall(r"(XK_RENDERER_ARM[^\n]*)", text)
window = re.findall(r"W2 t=(\d+) procs=(\d+) log=(\d+) wins=(\d+)", text)
page = re.findall(r"(PAGE_OK[^\n]*|PAGE_FAIL[^\n]*)", text)
trace = re.findall(r"trace_enabled=(\d+)", text)
xready = re.findall(r"X5 xsock=(\S+)", text)

doc = {
    "schema": "xk-20261111-pss-browser-smoke/1",
    "generated_utc": NOW,
    "vm": VM,
    "kernel_sha256": sha(BIN),
    "boot_ready": (OUT / "boot-ready.txt").read_text(encoding="utf-8").strip(),
    "driver_end": (OUT / "driver-finished.txt").read_text(encoding="utf-8").strip(),
    "trace_state": trace,
    "page_install": page,
    "x_socket": xready,
    "window_probe": window[-3:],
    "pss_rounds": rounds,
    "pss_members": members,
    "peak_pss_kb": int(peak[-1]) if peak else None,
    "renderer_arm_lines": arm,
    "elapsed_s": round(time.time() - started, 1),
    "scope": "ENGINEERING_SMOKE_ONLY",
}
(OUT / "browser-smoke.json").write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({
    "vm": VM, "driver_end": doc["driver_end"], "trace": trace,
    "page": page, "x_socket": xready, "windows": window[-1:] or [],
    "rounds": len(rounds), "members": len(members), "peak_kb": doc["peak_pss_kb"],
    "renderer_arm": len(arm), "elapsed_s": doc["elapsed_s"],
}, ensure_ascii=False))

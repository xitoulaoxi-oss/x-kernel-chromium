"""Task book 11 stage D: one renderer-level fault injection per session.

Each session boots the same kernel, starts X/JWM, launches Chromium on the
chosen page, and runs a guest-side injection script that prints DIAG_* lines.
The host only archives the console and re-checks those lines; it never asserts
an outcome the guest did not print.
"""
import datetime
import functools
import hashlib
import http.server
import json
import pathlib
import re
import socket
import subprocess
import sys
import threading
import time

REPO = pathlib.Path(r"D:\x-kernel-dsh-bridge\submission\for github")
T03 = pathlib.Path(sys.argv[1])
NAME = sys.argv[2]
MODE = sys.argv[3]
if MODE not in ("crash", "hang", "leak", "negative"):
    raise SystemExit("mode must be crash|hang|leak|negative")
PAGE = sys.argv[4] if len(sys.argv) > 4 else "official"
OUT = T03 / "diagnostics" / NAME
STAGE = OUT / "stage"
OUT.mkdir(parents=True, exist_ok=True)
STAGE.mkdir(parents=True, exist_ok=True)

BIN = REPO / "artifacts/xk-pss-slice-12.bin"
DISK = pathlib.Path(r"D:\x-kernel-dsh-bridge\delivered\agentos-disk.img")
QEMU = pathlib.Path(r"C:\Program Files\qemu\qemu-system-aarch64.exe")


def sha(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


SERIAL_PORT, HTTP_PORT = free_port(), free_port()
PAGE_URL = ("/usr/share/kiosk/official/index.html" if PAGE == "official"
            else "/usr/share/kiosk/diag/diag-leak.html")

files = [
    (REPO / "pages/index.html", "index.html"),
    (REPO / "pages/diag-leak.html", "diag-leak.html"),
    (REPO / "guest/cdp-policy.sh", "cdp-policy.sh"),
    (REPO / "guest/x1-input.sh", "x1-input.sh"),
    (REPO / "guest/x2-xorg.sh", "x2-xorg.sh"),
    (REPO / "guest/y3-jwm-stock.sh", "y3-jwm-stock.sh"),
    (REPO / "build/20261111/diag/diag-renderer.sh", "diag-renderer.sh"),
]
for src, name in files:
    (STAGE / name).write_bytes(src.read_bytes())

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
    "-monitor", "none", "-display", "none", "-no-reboot", "-snapshot",
]
(OUT / "qemu-cmd.txt").write_text(" ".join(cmd) + "\n", encoding="utf-8")

console = bytearray()
proc = sock = None
try:
    stdout = (OUT / "qemu.stdout.log").open("wb")
    stderr = (OUT / "qemu.stderr.log").open("wb")
    proc = subprocess.Popen(cmd, stdout=stdout, stderr=stderr)
    deadline = time.time() + 120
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
    (OUT / "boot-ready.txt").write_text("READY\n" if ready else "NO_PROMPT\n", encoding="utf-8")
    setup = [
        "cat /proc/self/xk-trace-on",
        f"wget -q -O /tmp/xk-diag.sh http://10.0.2.2:{HTTP_PORT}/diag-renderer.sh && "
        "chmod +x /tmp/xk-diag.sh && sha256sum /tmp/xk-diag.sh",
        f"mkdir -p /usr/share/kiosk/official /usr/share/kiosk/diag && "
        f"wget -q -O /usr/share/kiosk/official/index.html http://10.0.2.2:{HTTP_PORT}/index.html && "
        f"wget -q -O /usr/share/kiosk/diag/diag-leak.html http://10.0.2.2:{HTTP_PORT}/diag-leak.html && "
        f"wget -q -O /tmp/x1-input.sh http://10.0.2.2:{HTTP_PORT}/x1-input.sh && "
        f"wget -q -O /tmp/x2-xorg.sh http://10.0.2.2:{HTTP_PORT}/x2-xorg.sh && "
        f"wget -q -O /tmp/y3-jwm-stock.sh http://10.0.2.2:{HTTP_PORT}/y3-jwm-stock.sh && "
        f"wget -q -O /tmp/cdp-policy.sh http://10.0.2.2:{HTTP_PORT}/cdp-policy.sh && "
        "sh /tmp/cdp-policy.sh >/dev/null 2>&1; echo STAGE_OK",
        "sh /tmp/x1-input.sh; sh /tmp/x2-xorg.sh; sh /tmp/y3-jwm-stock.sh; echo GRAPHICS_OK",
    ]
    for c in setup:
        sock.sendall((c + "\n").encode())
        pump(120, r"kylin-x:.*[#$]")
    sock.sendall((f"sh /tmp/xk-diag.sh {MODE} {PAGE_URL}\n").encode())
    done = pump(240, r"DIAG_END")
    (OUT / "diag-finished.txt").write_text("DIAG_END\n" if done else "DIAG_TIMEOUT\n",
                                           encoding="utf-8")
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
lines = re.findall(r"^DIAG_[A-Z_]+[^\r\n]*", text, re.M)


def kv(line):
    return dict(tok.split("=", 1) for tok in line.split() if "=" in tok)


parsed = [{"raw": l, **kv(l)} for l in lines]
entry = {"mode": MODE, "page": PAGE_URL, "lines": parsed,
         "segfault": re.findall(r"segfault at[^\r\n]*", text),
         "trace": re.findall(r"trace_enabled=(\d+)", text)}
(OUT / "diag.json").write_text(json.dumps(entry, ensure_ascii=False, indent=2) + "\n",
                               encoding="utf-8")
print(json.dumps({"diag": NAME, "mode": MODE, "lines": len(parsed),
                  "segfault": len(entry["segfault"])}, ensure_ascii=False))

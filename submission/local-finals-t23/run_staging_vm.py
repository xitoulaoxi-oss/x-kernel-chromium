"""Task book 11 formal sample runner.

One QEMU session per sample. Adds QMP screendump first-frame evidence,
per-arm NET_T0, environment fingerprint and a machine-readable sample.json.
The R55 gate itself is applied by summarize_formal.py over the archived output.
"""
import datetime
import functools
import hashlib
import http.server
import json
import os
import pathlib
import platform
import re
import shutil
import socket
import statistics
import subprocess
import sys
import threading
import time
import uuid

def _pillow_python():
    """Pick an interpreter that can actually import Pillow.

    The Windows ``py`` launcher honours the ``#!/usr/bin/env python3`` shebang
    in host/screen_stats.py and can therefore land on an interpreter without
    Pillow, which silently removes the first-frame metric.  Resolve once and
    fail loudly instead.
    """
    cands = [["py", "-3.12"], [sys.executable],
             [r"C:\Users\a\AppData\Local\Programs\Python\Python312\python.exe"]]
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

REPO = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(REPO / "host"))
from qmp_memory_export import Qmp  # noqa: E402
from mode_staging import resolve_staged_files  # noqa: E402

# Remove duplicate case-insensitive proxy keys before any child process starts.
for _k in list(os.environ):
    if _k.lower() in {"http_proxy", "https_proxy", "all_proxy", "no_proxy"}:
        os.environ.pop(_k, None)
T03 = pathlib.Path(sys.argv[1])
VM = sys.argv[2] if len(sys.argv) > 2 else "formal-before-01"
ARM = sys.argv[3] if len(sys.argv) > 3 else "before"
if ARM not in ("before", "control", "preload"):
    raise SystemExit("arm must be before|control|preload")
VARIANT = sys.argv[4] if len(sys.argv) > 4 else "file"
if VARIANT not in ("file", "http"):
    raise SystemExit("variant must be file|http")
SCOPE = sys.argv[5] if len(sys.argv) > 5 else "formal"
if SCOPE not in ("formal", "probe"):
    raise SystemExit("scope must be formal|probe")
extra = sys.argv[6:]
if extra not in ([], ["--fast-2d"]):
    raise SystemExit("expected only --fast-2d after scope")
FAST_2D = bool(extra)
if FAST_2D and VARIANT != "file":
    raise SystemExit("the 2D fast mode requires the file variant")
LAUNCH_MODE = "fast-2d" if FAST_2D else "standard"
DRIVER = "xk-main43.sh" if VARIANT == "file" else "xk-main24.sh"
X4 = "xk-x4-cdp33.sh" if VARIANT == "file" else "xk-x4-cdp22.sh"
OUT = T03 / "measure" / ("probes" if SCOPE == "probe" else "sessions") / VM
STAGE = OUT / "stage"
OUT.mkdir(parents=True, exist_ok=True)
STAGE.mkdir(parents=True, exist_ok=True)
NOW = datetime.datetime.now(datetime.timezone.utc).isoformat()
NONCE = "xk14-" + uuid.uuid4().hex[:12]
DURATION = 130

BIN = REPO / "kernel/xk-t26-crashpad.bin"
DISK = REPO / "disk.img"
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
CDP_HOST_PORT = free_port()
files = resolve_staged_files(REPO, LAUNCH_MODE, VARIANT)
for src, name in files:
    data = src.read_bytes()
    if FAST_2D and name == DRIVER:
        anchor = b'export XK_CDP_ARGS="--disable-high-precision-scrolling"'
        if data.count(anchor) != 1:
            raise SystemExit("could not identify the standard Chromium arguments")
        data = data.replace(anchor, b'export XK_CDP_ARGS="--disable-high-precision-scrolling --disable-software-rasterizer"', 1)
    if name in (DRIVER, X4):
        data = (data.replace(b"PORT_TOKEN", str(HTTP_PORT).encode())
                    .replace(b"NONCE_TOKEN", NONCE.encode())
                    .replace(b"ARM_TOKEN", ARM.encode())
                    .replace(b"DUR_TOKEN", str(DURATION).encode()))
    (STAGE / name).write_bytes(data)
(STAGE / "serve-manifest.json").write_text(json.dumps(
    {"nonce": NONCE, "arm": ARM, "launch_mode": LAUNCH_MODE,
     "files": [{"name": n,
                "source_relpath": (str(pathlib.Path(src).relative_to(REPO)).replace("\\", "/")
                                   if pathlib.Path(src).is_relative_to(REPO) else str(src)),
                "source_sha256": sha(src),
                "sha256": sha(STAGE / n)} for src, n in files]}, indent=2) + "\n",
    encoding="utf-8")

qemu_version = ""
try:
    qemu_version = subprocess.run([str(QEMU), "--version"], capture_output=True,
                                  text=True).stdout.splitlines()[0]
except Exception:
    pass
env = {
    "host_cpu": platform.processor() or platform.machine(),
    "host_cpu_count": os.cpu_count(),
    "host_os": platform.platform(),
    "qemu_version": qemu_version,
    "accel": "tcg (pure software, no KVM/HVF)",
    "kernel_sha256": sha(BIN),
    "disk_head_sha256_prefix": hashlib.sha256(
        DISK.open("rb").read(1 << 20)).hexdigest()[:16],
    "page_sha256": sha(REPO / "pages/index.html"),
    "cdp_client_sha256": sha(REPO / "guest/xkcdp36"),
    "driver_sha256": sha(STAGE / DRIVER),
    "page_channel": VARIANT,
    "launch_mode": LAUNCH_MODE,
    "trace_default": "OFF",
    "frame_python": PY_EXE,
    "frame_interval_s": 5.0,
}

handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(STAGE))
httpd = http.server.ThreadingHTTPServer(("0.0.0.0", HTTP_PORT), handler)
threading.Thread(target=httpd.serve_forever, daemon=True).start()

cmd = [
    str(QEMU), "-M", "virt", "-cpu", "cortex-a72", "-m", "4G", "-smp", "4",
    "-accel", "tcg", "-kernel", str(BIN),
    "-drive", "id=disk0,if=none,format=raw,file=" + str(DISK),
    "-device", "virtio-blk-pci,drive=disk0", "-device", "virtio-gpu-pci",
    "-vga", "none", "-device", "virtio-keyboard-pci", "-device", "virtio-mouse-pci",
    "-netdev", f"user,id=net0,hostfwd=tcp:127.0.0.1:{CDP_HOST_PORT}-:9222", "-device", "virtio-net-pci,netdev=net0",
    "-serial", f"tcp:127.0.0.1:{SERIAL_PORT},server=on,wait=off",
    "-qmp", f"tcp:127.0.0.1:{QMP_PORT},server=on,wait=off",
    "-monitor", "none", "-display", "none", "-no-reboot", "-snapshot",
]
(OUT / "qemu-cmd.txt").write_text(" ".join(cmd) + "\n", encoding="utf-8")

console = bytearray()
proc = None
sock = None
stop_evt = threading.Event()
t0_seen = threading.Event()
frame_result = {}
t0_host = [None]
launch_t = time.time()


FRAME_DIR = OUT / "frames"
FRAME_DIR.mkdir(exist_ok=True)


def screendump_once(name="final.png"):
    """One screendump, used as pixel proof that the page really painted.

    Continuous framebuffer reads are not used: on this guest they starve the
    network service and stop the navigation from ever committing.
    """
    png = FRAME_DIR / name
    try:
        s = socket.create_connection(("127.0.0.1", QMP_PORT), timeout=3)
        s.settimeout(5)
        f = s.makefile("rwb", buffering=0)
        f.readline()
        f.write(b'{"execute":"qmp_capabilities"}\n')
        f.readline()
        payload = json.dumps({"execute": "screendump",
                              "arguments": {"filename": str(png), "format": "png"}})
        f.write((payload + "\n").encode())
        for _ in range(10):
            line = f.readline()
            if not line or b'"return"' in line or b'"error"' in line:
                break
        s.close()
        deadline = time.time() + 5
        while time.time() < deadline and not png.is_file():
            time.sleep(0.05)
        if not png.is_file():
            return {"error": "screendump produced no file"}
        r = subprocess.run(PY_CMD + [str(REPO / "host/screen_stats.py"), str(png)],
                           capture_output=True, text=True, timeout=60)
        if r.returncode != 0:
            return {"error": (r.stderr or r.stdout).strip()[:200]}
        st = json.loads(r.stdout)
        st["file"] = name
        return st
    except Exception as exc:
        return {"error": repr(exc)[:200]}


def host_reference():
    """Independent .NET client against the same DevTools endpoint via hostfwd."""
    reference = REPO / "build/20261113/host_cdp_reference.ps1"
    if not reference.is_file() or not t0_seen.wait(280):
        return
    time.sleep(45)
    out = OUT / "host-reference.json"
    try:
        r = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
             "-File", str(reference),
             "-Port", str(CDP_HOST_PORT), "-Out", str(out)],
            capture_output=True, text=True, timeout=120)
        (OUT / "host-reference.out").write_text(
            (r.stdout or "") + (r.stderr or ""), encoding="utf-8")
    except Exception as exc:
        (OUT / "host-reference.out").write_text(repr(exc), encoding="utf-8")


threading.Thread(target=host_reference, daemon=True).start()

try:
    stdout = (OUT / "qemu.stdout.log").open("wb")
    stderr = (OUT / "qemu.stderr.log").open("wb")
    launch_t = time.time()
    proc = subprocess.Popen(cmd, stdout=stdout, stderr=stderr)
    (OUT / "qemu-owner.json").write_text(json.dumps(
        {"pid": proc.pid, "started_utc": NOW, "executable": str(QEMU),
         "launch_epoch": launch_t}, indent=2) + "\n", encoding="utf-8")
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
                    if b"NET_T0 " in console and not t0_seen.is_set():
                        t0_host[0] = time.time()
                        t0_seen.set()
            except socket.timeout:
                pass
            if pattern and pattern.search(console.decode("utf-8", "replace")):
                return True
        return False

    ready = pump(180, r"kylin-x:.*[#$]")
    (OUT / "boot-ready.txt").write_text(("READY\n" if ready else "NO_PROMPT\n"), encoding="utf-8")
    commands = [
        "cat /proc/self/xk-trace-on",
        f"wget -q -O /tmp/{DRIVER} http://10.0.2.2:{HTTP_PORT}/{DRIVER} && "
        f"sha256sum /tmp/{DRIVER}",
        f"sh /tmp/{DRIVER}",
    ]
    for c in commands[:-1]:
        sock.sendall((c + "\n").encode())
        pump(20, r"kylin-x:.*[#$]")
    sock.sendall((commands[-1] + "\n").encode())
    finished = pump(400, "RENDERER_RUN_END")
    frame_result.update(screendump_once("final.png"))
    (OUT / "driver-finished.txt").write_text(
        ("RENDERER_RUN_END\n" if finished else "DRIVER_TIMEOUT\n"), encoding="utf-8")
    if finished:
        sock.sendall(
            b'echo "XK_STAGED_HASHES_"BEGIN; '
            b'sha256sum /tmp/xk-main43.sh /tmp/xk-x1-input.sh /tmp/xk-y3-jwm-stock.sh /tmp/xk-x2-xorg.sh 2>/dev/null; '
            b'echo "XK_STAGED_HASHES_"END\n'
        )
        pump(15, r"(?m)^XK_STAGED_HASHES_END\r?$")
finally:
    stop_evt.set()
    if sock:
        try:
            sock.close()
        except OSError:
            pass
    shutdown = {"qmp_quit": False, "shutdown_s": None, "within_5s": False}
    if proc:
        t0 = time.monotonic()
        try:
            q = Qmp(QMP_PORT)
            try:
                q.cmd({"execute": "quit"})
                shutdown["qmp_quit"] = True
            finally:
                q.close()
        except Exception as exc:
            shutdown["qmp_error"] = repr(exc)[:200]
        try:
            proc.wait(timeout=5)
            shutdown["shutdown_s"] = round(time.monotonic() - t0, 3)
            shutdown["within_5s"] = shutdown["shutdown_s"] <= 5.0
        except Exception:
            try:
                proc.terminate()
                proc.wait(timeout=5)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
            shutdown["shutdown_s"] = round(time.monotonic() - t0, 3)
            shutdown["within_5s"] = False
    exit_code = proc.returncode if proc else None
    shutdown["exit_code"] = exit_code
    (OUT / "shutdown.json").write_text(json.dumps(shutdown, indent=2) + "\n", encoding="utf-8")
    try:
        httpd.shutdown()
    except Exception:
        pass
    (OUT / "console.log").write_bytes(bytes(console))



text = console.decode("utf-8", "replace")


def kv(line):
    out = {}
    for tok in line.strip().split():
        if "=" in tok:
            k, v = tok.split("=", 1)
            out[k] = v
    return out


facts_lines = re.findall(r"^CDP_FACTS[^\r\n]*", text, re.M)
facts = kv(facts_lines[-1]) if facts_lines else {}
ready_lines = [kv(l) for l in re.findall(r"^XK_RENDERER_READY[^\r\n]*", text, re.M)]
real = [r for r in ready_lines if r.get("nonce") == NONCE]
t0 = re.findall(r"NET_T0 ([0-9.]+) ARM=([a-z]+)", text)
peak = re.findall(r"PSS_PEAK peak_pss_kb=(\d+)", text)
rounds = re.findall(r"^PSS_ROUND[^\r\n]*", text, re.M)
trace = re.findall(r"trace_enabled=(\d+)", text)
mem = re.search(r"GUEST_MEM_BEGIN\r?\n(.*?)\r?\nGUEST_MEM_END", text, re.S)
(OUT / "guest-mem.log").write_text((mem.group(1) if mem else "") + "\n", encoding="utf-8")

first_frame = None
if facts.get("fcp_ms") and t0 and t0_host[0]:
    fcp_epoch = (float(facts["time_origin_ms"]) + float(facts["fcp_ms"])) / 1000.0
    first_frame = round((t0_host[0] - launch_t) + (fcp_epoch - float(t0[0][0])), 3)
frame_is_evidence = (first_frame is not None and bool(real)
                     and not frame_result.get("blank", True))
page_load_ms = float(facts.get("load_event_end_ms", 0) or 0)
renderer_create_s = None
if facts.get("realtime_ms") and t0:
    renderer_create_s = round(float(facts["realtime_ms"]) / 1000.0 - float(t0[0][0]), 3)
peak_kb = int(peak[-1]) if peak else None

reasons = []
if (OUT / "driver-finished.txt").read_text(encoding="utf-8").strip() != "RENDERER_RUN_END":
    reasons.append("driver did not reach RENDERER_RUN_END")
if not facts:
    reasons.append("no CDP_FACTS")
if not real:
    reasons.append("no valid renderer completion marker")
expected_url = ("/usr/share/kiosk/official/index.html" if VARIANT == "file"
                else "/index.html")
if facts.get("page_url") and expected_url not in facts["page_url"]:
    reasons.append("page url is not the official page: " + facts["page_url"])
if facts.get("page_url") and VARIANT == "http" and not facts["page_url"].startswith("http://"):
    reasons.append("page url is not the http channel: " + facts["page_url"])
if first_frame is None:
    reasons.append("no first-contentful-paint timing")
if frame_result.get("blank", True):
    reasons.append("final screendump is blank or missing")
if not peak_kb:
    reasons.append("no PSS peak")
if len(rounds) < 5:
    reasons.append("fewer than 5 PSS rounds")
if any("incomplete=0" not in r for r in rounds):
    reasons.append("incomplete PSS round")
if trace and trace[-1] != "0":
    reasons.append("trace enabled")
if len(t0) != 1 or t0[0][1] != ARM:
    reasons.append("NET_T0 missing/duplicate/arm mismatch")

sample = {
    "schema": "xk-20261111-formal-sample/1", "generated_utc": NOW,
    "vm": VM, "arm": ARM, "nonce": NONCE, "scope": ("PROBE_NAVIGATION" if SCOPE == "probe" else "FORMAL_THREE_ARM_SAMPLE"),
    "environment": env,
    "metrics": {
        "first_frame_s": first_frame,
        "first_frame_colors": frame_result.get("colors"),
        "first_paint_ms": float(facts.get("first_paint_ms") or 0) or None,
        "page_load_ms": page_load_ms,
        "renderer_create_s": renderer_create_s,
        "peak_pss_kb": peak_kb,
    },
    "anchors": {"net_t0": t0, "load_end": (float(facts.get("time_origin_ms", 0) or 0)
                + page_load_ms) / 1000.0 if facts else None,
                "cdp_facts": facts, "real_markers": real,
                "net_t0_host_offset_s": (round(t0_host[0] - launch_t, 3)
                                         if t0_host[0] else None)},
    "pss_rounds": len(rounds), "trace_state": trace,
    "driver_end": (OUT / "driver-finished.txt").read_text(encoding="utf-8").strip(),
    "qemu_exit_code": exit_code,
    "qemu_stop": "runner_terminate_after_RENDERER_RUN_END",
    "valid": not reasons, "invalid_reasons": reasons,
    "ports": {"serial": SERIAL_PORT, "qmp": QMP_PORT, "http": HTTP_PORT},
    "first_frame_evidence": {
        "method": "performance first-contentful-paint anchored to the host clock "
                  "at NET_T0; one final screendump as pixel proof",
        "screendump": frame_result.get("file"),
        "screendump_colors": frame_result.get("colors"),
        "screendump_blank": frame_result.get("blank"),
        "screendump_dominant_fraction": frame_result.get("dominant_fraction"),
        "valid": frame_is_evidence,
    },
}
(OUT / "sample.json").write_text(json.dumps(sample, ensure_ascii=False, indent=2) + "\n",
                                 encoding="utf-8")
(OUT / "run-state.json").write_text(json.dumps({"vm": VM, "arm": ARM, "nonce": NONCE,
                                               "environment": env}, indent=2) + "\n",
                                    encoding="utf-8")
print(json.dumps({"vm": VM, "arm": ARM, "valid": sample["valid"],
                  "reasons": reasons, "first_frame_s": first_frame,
                  "page_load_ms": page_load_ms, "renderer_create_s": renderer_create_s,
                  "peak_pss_kb": peak_kb, "elapsed_s": round(time.time() - launch_t, 1)},
                 ensure_ascii=False))

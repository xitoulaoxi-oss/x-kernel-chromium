#!/usr/bin/env python3
"""Task book 01, first A-line VM: verify slice-6 PFN coverage and the new probe.

Starts one QEMU TCG VM with a temporary disk view, stages the probe over the
run's own HTTP server, drives the serial console, and writes structured results.
"""
import datetime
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
import functools

REPO = pathlib.Path(r"D:\x-kernel-dsh-bridge\submission\for github")
T01 = pathlib.Path(sys.argv[1])
OUT = T01 / (sys.argv[2] if len(sys.argv) > 2 else "guest-n1")
STAGE = OUT / "stage"
OUT.mkdir(parents=True, exist_ok=True)
STAGE.mkdir(parents=True, exist_ok=True)
NOW = datetime.datetime.now(datetime.timezone.utc).isoformat()

BIN = REPO / "artifacts/xk-mapcount-slice-11.bin"
DISK = pathlib.Path(r"D:\x-kernel-dsh-bridge\delivered\agentos-disk.img")
QEMU = pathlib.Path(r"C:\Program Files\qemu\qemu-system-aarch64.exe")
if not QEMU.is_file():
    QEMU = pathlib.Path(shutil.which("qemu-system-aarch64") or "qemu-system-aarch64")

for src, name in ((REPO / "guest/xkroll11e_test", "xkroll11e_test"),
                  (REPO / "guest/rollall-test12e.sh", "rollall-test12e.sh")):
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
        "cat /proc/self/xk-mapcount | head -1",
        "cat /proc/self/xk-unmap-events | head -3",
        "cat /proc/self/xk-diag",
        "cat /proc/self/xk-ram-regions",
        "cat /proc/self/xk-unmap-skips | head -1",
        "cat /proc/self/xk-trace-pfn | head -1",
        "cat /proc/self/xk-count-100000",
        "cat /proc/self/xk-count-13ffff",
        "cat /proc/self/xk-count-140000",
        f"wget -q -O /tmp/xk-xkroll11e_test http://10.0.2.2:{HTTP_PORT}/xkroll11e_test && sha256sum /tmp/xk-xkroll11e_test",
        "chmod +x /tmp/xk-xkroll11e_test && test -x /tmp/xk-xkroll11e_test && echo PROBE_EXEC_OK",
        f"wget -q -O /tmp/xk-rollall-test12e.sh http://10.0.2.2:{HTTP_PORT}/rollall-test12e.sh && sha256sum /tmp/xk-rollall-test12e.sh",
        "sh /tmp/xk-rollall-test12e.sh",
    ]
    for c in commands[:-1]:
        sock.sendall((c + "\n").encode())
        pump(25, r"kylin-x:.*[#$]")
    sock.sendall((commands[-1] + "\n").encode())
    finished = pump(300, r"ALL12_END")
    (OUT / "driver-finished.txt").write_text(
        ("ALL12_END\n" if finished else "DRIVER_TIMEOUT\n"), encoding="utf-8")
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


def find(pattern, default=None):
    m = re.search(pattern, text)
    return m.group(1) if m else default


tracked = find(r"tracked_frames=(\d+)")
pfn_1048576 = find(r"pfn=1048576 count=(\d+)")
pfn_1310719 = find(r"pfn=1310719 count=(\d+)")
oob = find(r"pfn=1310720 error=(OUT_OF_RANGE) max=(\d+)")
oob_line = find(r"(pfn=1310720 error=OUT_OF_RANGE max=\d+)")
checks = re.findall(r"CHK (\S+) (PASS|FAIL)", text)
fails = [n for n, v in checks if v == "FAIL"]

pfn_doc = {
    "schema": "xk-20261111-t01-pfn-runtime/1",
    "generated_utc": NOW,
    "candidate": "xk-mapcount-slice-11",
    "vm": OUT.name,
    "tracked_frames": int(tracked) if tracked else None,
    "expected_tracked_frames": 1310720,
    "pfn_1048576": pfn_1048576,
    "pfn_1310719": pfn_1310719,
    "out_of_range_line": oob_line,
    "verdict": "PFN_COVERAGE_RUNTIME_PASS" if (
        tracked == "1310720" and pfn_1048576 == "0" and pfn_1310719 == "0" and oob_line
    ) else "PFN_COVERAGE_INCOMPLETE",
    "limitation": "Table/procfs boundary proven at runtime; the >=4GiB real user mapping is measured separately by xk-alloc-high in this run.",
}
(OUT / "pfn-runtime.json").write_text(json.dumps(pfn_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

probe_doc = {
    "schema": "xk-20261111-t01-probe-runtime/1",
    "generated_utc": NOW,
    "probe_sha256": sha(REPO / "guest/xkroll11e_test"),
    "driver_sha256": sha(REPO / "guest/rollall-test12e.sh"),
    "boot_ready": (OUT / "boot-ready.txt").read_text(encoding="utf-8").strip(),
    "driver_end": (OUT / "driver-finished.txt").read_text(encoding="utf-8").strip(),
    "checks": [{"name": n, "result": v} for n, v in checks],
    "failed_checks": fails,
    "installed_events": re.findall(r"RB9_CHECKS rc=(-?\d+) n=(\d+)", text),
    "child_queries": re.findall(r"RB9_CHILD i=\d+ va=0x[0-9a-f]+ present_in_child=(-?\d+)", text),
    "reuse_before": re.findall(r"RE9_BEFORE i=(\d+) pfn=(\d+) rc=(-?\d+) count=(\d+)", text),
    "reuse_free": re.findall(r"RE9_FREE i=(\d+) pfn=(\d+) before=(\d+) after=(\d+) expected=(\d+) rc=(-?\d+)", text),
    "diag_device": re.findall(r"device_probe pfn=(\d+) paddr=0x([0-9a-f]+) before=(\d+) after_map=(\d+) after_unmap=(\d+)", text),
    "diag_normal": re.findall(r"normal_probe pfn=(\d+) before=(\d+) after_map=(\d+) after_unmap=(\d+)", text),
    "diag_high_frame": re.findall(r"high_frame pfn=(\d+) physical_4gib_above=(\w+) table_frames=(\d+)", text),
    "device_pte_real": re.findall(r"device_pte_real va=0x([0-9a-f]+) paddr=0x([0-9a-f]+) pfn=(\d+) map_ok=(\w+) pte_present=(\d+) pte_flags=(\S+) before=(\d+) after_map=(\d+) after_unmap=(\d+) unmap_ok=(\w+)", text),
    "normal_pte_real": re.findall(r"normal_pte_real same_va=0x([0-9a-f]+) map_ok=(\w+) pte_present=(\d+) pte_flags=(\S+) before=(\d+) after_map=(\d+) after_unmap=(\d+) unmap_ok=(\w+)", text),
    "high_frame_real": re.findall(r"high_frame_real va=0x([0-9a-f]+) paddr=0x([0-9a-f]+) pfn=(\d+) physical_4gib_above=(\w+) map_ok=(\w+) pte_present=(\d+) pte_flags=(\S+) before=(\d+) after_map=(\d+) after_unmap=(\d+) unmap_ok=(\w+) source_region=(.+?) region_end=0x([0-9a-f]+) diagnostic_allocation=(\w+)", text),
    "ram_regions": re.findall(r"ram_region name=(.+?) paddr=0x([0-9a-f]+) size=0x([0-9a-f]+) end=0x([0-9a-f]+) max_pfn=(\d+) flags=0x([0-9a-f]+) free=(\w+)", text),
    "pfn_classes": re.findall(r"pfn_class (\S+) pfn=(\d+)[^\n]*", text),
    "pfn_class_hole": re.findall(r"pfn_class hole pfn=(\d+) count=(\d+) in_table=(\w+) in_ram_region=(\w+) gap_available=(\w+)", text),
    "peer_lines": re.findall(r"PEER[^\n]*", text),
    "target_aspace": re.findall(r"rollback_events_total=\d+ target_aspace=(0x[0-9a-f]+)", text),
    "last_hit_aspace": re.findall(r"last_hit_aspace=(0x[0-9a-f]+)", text),
    "map_events": re.findall(r"map_event seq=\d+ va=0x([0-9a-f]+) pfn=(\d+) before=(\d+) after=(\d+) flags=0x([0-9a-f]+)", text),
    "skip_events": re.findall(r"skip_event seq=\d+ kind=(\d+) va=0x([0-9a-f]+) pfn=(\d+) flags=0x([0-9a-f]+) shift=(\d+)", text),
    "skip_header": re.findall(r"(skip_events_total=\d+ skip_unused=\d+ skip_stale=\d+ skip_non_table=\d+ skip_walk_error=\d+)", text),
    "sparse_pte": re.findall(r"SP10_PTE i=(\d+) va=0x([0-9a-f]+) rc=(-?\d+) present=(-?\d+) pte_pfn=(\d+) count=(\d+)", text),
    "reuse_pte": re.findall(r"RE10_PTE i=(\d+) va=0x([0-9a-f]+) rc=(-?\d+) present=(-?\d+) pte_pfn=(\d+)", text),
    "histograms": re.findall(r"HIST (\S+) ([^\n]*)", text),
    "trace_events": re.findall(r"TR (\S+) (trace seq=\d+ path=\d+ va=0x[0-9a-f]+ pfn=\d+ before=\d+ after=\d+ flags=0x[0-9a-f]+ aux=\d+)", text),
    "trace_headers": re.findall(r"TR \S+ (trace_head=\d+ trace_pfns=[^ ]+ trace_va=0x[0-9a-f]+-0x[0-9a-f]+)", text),
    "sparse_after1": re.findall(r"SP9_AFTER1 hole=(\d+):(\d+) kept=(\d+):(\d+)", text),
    "sparse_after2": re.findall(r"SP9_AFTER2 hole=(\d+):(\d+) kept=(\d+):(\d+)", text),
    "shared": re.findall(r"SH9_(TWO|ONE|ZERO) rc=(-?\d+) count=(\d+)", text),
    "verdict": ("PROBE_ALL_CHECKS_PASS" if not fails else "PROBE_PARTIAL"),
}
(OUT / "probe-runtime.json").write_text(json.dumps(probe_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

(OUT / "round-report.md").write_text(f"""# 任务书 06 · slice-9b A 线 QEMU（已定位修复复验）

- 时间：{NOW}
- 候选：`xk-mapcount-slice-11.bin` SHA-256 `{sha(BIN)}`
- 命令：`qemu-cmd.txt`；串口/QMP/HTTP 端口 {SERIAL_PORT}/{QMP_PORT}/{HTTP_PORT}
- 磁盘视图：`-snapshot`，原镜像未写入

## 结果

- 启动提示符：{(OUT / 'boot-ready.txt').read_text(encoding='utf-8').strip()}
- 驱动收尾：{(OUT / 'driver-finished.txt').read_text(encoding='utf-8').strip()}
- `tracked_frames` = {tracked}（期望 1310720）
- PFN 1048576 = {pfn_1048576}，PFN 1310719 = {pfn_1310719}，PFN 1310720 = {oob_line}
- PFN 运行时裁决：`{pfn_doc['verdict']}`
- 探针 CHK 共 {len(checks)} 项，FAIL {len(fails)} 项

## 边界

本场只验证计数表容量与 procfs 边界，以及探针的回滚/稀疏/共享链路。
**高帧 0→1→0、设备属性谓词、注入身份绑定与原子消费仍未闭合**，`MAPCOUNT_SLICE_PASS` 不声称。
""", encoding="utf-8")

print(json.dumps({
    "pfn_verdict": pfn_doc["verdict"],
    "tracked": tracked,
    "checks": len(checks),
    "fails": len(fails),
    "driver_end": probe_doc["driver_end"],
    "out": str(OUT),
}, ensure_ascii=False))

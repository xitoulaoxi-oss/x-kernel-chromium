#!/usr/bin/env python3
"""Derive slice-8 probe, driver and VM runner from the slice-7 originals."""
import pathlib

REPO = pathlib.Path(r"D:\x-kernel-dsh-bridge\submission\for github")

# ---- probe ---------------------------------------------------------------
src = (REPO / "build/20261111/xkroll7_test.c").read_text(encoding="utf-8")
s = src
for a, b in (("RB7_", "RB8_"), ("SP7_", "SP8_"), ("SH7_", "SH8_"),
             ("RE7_", "RE8_"), ("RS7_", "RS8_"), ("xk-go-rb7", "xk-go-rb8")):
    s = s.replace(a, b)

s = s.replace("unsigned long old[8], c = 0, seen = 0;",
              "unsigned long old[8], before[8], c = 0, seen = 0;")
old = """    munmap(p, len);
    for (i = 0; i < 8; i++) {
        rc = count_by_pfn(old[i], &c);
        printf("RE8_FREE i=%d pfn=%lu rc=%d count=%lu\\n", i, old[i], rc, c);
        chk(rc == 0 && c == 0, "freed_zero");
    }
"""
new = """    for (i = 0; i < 8; i++) {
        rc = count_by_pfn(old[i], &before[i]);
        printf("RE8_BEFORE i=%d pfn=%lu rc=%d count=%lu\\n", i, old[i], rc, before[i]);
        chk(rc == 0, "before_readable");
    }
    munmap(p, len);
    for (i = 0; i < 8; i++) {
        unsigned long expected = before[i] > 0 ? before[i] - 1 : 0;
        rc = count_by_pfn(old[i], &c);
        printf("RE8_FREE i=%d pfn=%lu before=%lu after=%lu expected=%lu rc=%d\\n",
               i, old[i], before[i], c, expected, rc);
        chk(rc == 0 && c == expected, "freed_delta_one");
    }
"""
if old not in s:
    raise SystemExit("reuse block not found")
s = s.replace(old, new, 1)
(REPO / "build/20261111/xkroll8_test.c").write_bytes(s.encode("utf-8"))

# ---- driver (LF only) -----------------------------------------------------
d = (REPO / "guest/rollall-test8.sh").read_bytes().decode("utf-8")
d = d.replace("xkroll7_test", "xkroll8_test").replace("RB7_", "RB8_")
d = d.replace("ALL8_BEGIN", "ALL9_BEGIN").replace("ALL8_END", "ALL9_END")
d = d.replace("xk-go-rb7", "xk-go-rb8").replace("xk-rb7.log", "xk-rb8.log")
d = d.replace("echo \"MAPCOUNT_BEGIN\"", "echo \"DIAG_BEGIN\"\ncat /proc/self/xk-diag 2>/dev/null\necho \"DIAG_END\"\necho \"MAPCOUNT_BEGIN\"")
(REPO / "guest/rollall-test9.sh").write_bytes(d.encode("utf-8"))

# ---- runner ---------------------------------------------------------------
r = (REPO / "build/20261111/run_slice7_vm.py").read_text(encoding="utf-8")
for a, b in (("xk-mapcount-slice-7.bin", "xk-mapcount-slice-8.bin"),
             ("xkroll7_test", "xkroll8_test"),
             ("rollall-test8.sh", "rollall-test9.sh"),
             ("ALL8_END", "ALL9_END"),
             ("RB7_", "RB8_"), ("SP7_", "SP8_"), ("SH7_", "SH8_"),
             ('"guest-b1"', '"guest-c1"')):
    r = r.replace(a, b)
r = r.replace('        "cat /proc/self/xk-unmap-events | head -3",\n',
              '        "cat /proc/self/xk-unmap-events | head -3",\n'
              '        "cat /proc/self/xk-diag",\n', 1)
# fix the stale probe-runtime parser
r = r.replace(
    '    "installed_events": re.findall(r"RB8_INSTALLED n=(\\d+)", text),\n'
    '    "child_queries": re.findall(r"RB8_CHILD va=0x[0-9a-f]+ not_mapped=(-?\\d+)", text),',
    '    "installed_events": re.findall(r"RB8_CHECKS rc=(-?\\d+) n=(\\d+)", text),\n'
    '    "child_queries": re.findall(r"RB8_CHILD i=\\d+ va=0x[0-9a-f]+ present_in_child=(-?\\d+)", text),\n'
    '    "reuse_before": re.findall(r"RE8_BEFORE i=(\\d+) pfn=(\\d+) rc=(-?\\d+) count=(\\d+)", text),\n'
    '    "reuse_free": re.findall(r"RE8_FREE i=(\\d+) pfn=(\\d+) before=(\\d+) after=(\\d+) expected=(\\d+) rc=(-?\\d+)", text),\n'
    '    "diag_device": re.findall(r"device_probe pfn=(\\d+) paddr=0x([0-9a-f]+) before=(\\d+) after_map=(\\d+) after_unmap=(\\d+)", text),\n'
    '    "diag_normal": re.findall(r"normal_probe pfn=(\\d+) before=(\\d+) after_map=(\\d+) after_unmap=(\\d+)", text),\n'
    '    "diag_high_frame": re.findall(r"high_frame pfn=(\\d+) physical_4gib_above=(\\w+) table_frames=(\\d+)", text),')
r = r.replace(
    '    "verdict": "PROBE_EXECUTED_REVIEW_REQUIRED",',
    '    "verdict": ("PROBE_ALL_CHECKS_PASS" if not fails else "PROBE_PARTIAL"),')
(REPO / "build/20261111/run_slice8_vm.py").write_bytes(r.encode("utf-8"))

print("slice8 assets written")
for p in ("build/20261111/xkroll8_test.c", "guest/rollall-test9.sh",
          "build/20261111/run_slice8_vm.py"):
    b = (REPO / p).read_bytes()
    print(p, "CR", b.count(b"\r"), "bytes", len(b))

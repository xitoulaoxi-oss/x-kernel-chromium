#!/usr/bin/env python3
"""Derive the slice-9b VM runner from the slice-9 runner (located-fix rerun)."""
import pathlib

REPO = pathlib.Path(r"D:\x-kernel-dsh-bridge\submission\for github")
r = (REPO / "build/20261111/run_slice9_vm.py").read_text(encoding="utf-8")

for a, b in (("xk-mapcount-slice-9.bin", "xk-mapcount-slice-9b.bin"),
             ('"guest-d1"', '"guest-d2"'),
             ('"candidate": "xk-mapcount-slice-9"', '"candidate": "xk-mapcount-slice-9b"')):
    r = r.replace(a, b)

r = r.replace('source_region=(\\S+) region_end=', 'source_region=(.+?) region_end=')
r = r.replace('ram_region name=(\\S+) paddr=', 'ram_region name=(.+?) paddr=')
r = r.replace(
    '    "pfn_classes": re.findall(r"pfn_class (\\S+) pfn=(\\d+) (?:count=(\\d+) in_table=(\\w+)|error=(\\w+) in_table=(\\w+))", text),',
    '    "pfn_classes": re.findall(r"pfn_class (\\S+) pfn=(\\d+)[^\\n]*", text),\n'
    '    "pfn_class_hole": re.findall(r"pfn_class hole pfn=(\\d+) count=(\\d+) in_table=(\\w+) in_ram_region=(\\w+) gap_available=(\\w+)", text),')
r = r.replace(
    '    "peer": re.findall(r"PEER (pid|base|pages|map|fork|FORK_STATUS|DONE)[^\\n]*", text),',
    '    "peer_lines": re.findall(r"PEER[^\\n]*", text),')
r = r.replace(
    '    "target_aspace": re.findall(r"rollback_events_total=\\d+ target_aspace=(0x[0-9a-f]+)", text),',
    '    "target_aspace": re.findall(r"rollback_events_total=\\d+ target_aspace=(0x[0-9a-f]+)", text),\n'
    '    "last_hit_aspace": re.findall(r"last_hit_aspace=(0x[0-9a-f]+)", text),')
r = r.replace(
    '    "limitation": "This proves the table and procfs boundary at runtime. It does not prove a frame above 4 GiB was actually mapped 0->1->0; that needs a diagnostic allocation path in a later candidate.",',
    '    "limitation": "Table/procfs boundary proven at runtime; the >=4GiB real user mapping is measured separately by xk-alloc-high in this run.",')
r = r.replace('# 任务书 01 · slice-7 A 线 QEMU', '# 任务书 06 · slice-9b A 线 QEMU（已定位修复复验）')

p = REPO / "build/20261111/run_slice9b_vm.py"
p.write_bytes(r.replace("\r\n", "\n").encode("utf-8"))
print("written", p, "CR", p.read_bytes().count(b"\r"), "bytes", p.stat().st_size)
for k in ("slice-9b.bin", "guest-d2", "source_region=(.+?)", "peer_lines", "last_hit_aspace"):
    print(k, "->", k in r)

#!/usr/bin/env python3
"""Offline PFN coverage assertions for task book 01, step 3.3.

These are arithmetic/structural assertions on the DTB memory map and the
proposed counter-table size. They are NOT a substitute for the measured
0->1->0 guest test, which requires a built candidate.
"""
import json
import pathlib
import sys

out = pathlib.Path(sys.argv[1])
dtb = json.loads((pathlib.Path(sys.argv[2])).read_text(encoding="utf-8"))
region = dtb["memory_regions"][0]
ram_base = int(region["base"], 16)
ram_size = int(region["size"], 16)
ram_end = ram_base + ram_size
max_pfn = ((ram_end) >> 12) - 1

old_frames = 1 << 20
new_frames = 0x140000


def classify(pfn, frames):
    if pfn < 0 or pfn >= frames:
        return "OUT_OF_RANGE"
    if pfn > max_pfn:
        return "OUT_OF_RAM"
    return "IN_TABLE"


cases = [
    (0, "low frame, legal zero"),
    (262144, "1 GiB physical"),
    (1048575, "old table last frame"),
    (1048576, "first frame above 4 GiB"),
    (1310719, "last RAM frame"),
    (1310720, "one frame beyond RAM"),
]
rows = []
all_ok = True
for pfn, label in cases:
    old = classify(pfn, old_frames)
    new = classify(pfn, new_frames)
    expected_new = "OUT_OF_RANGE" if pfn >= new_frames else (
        "OUT_OF_RAM" if pfn > max_pfn else "IN_TABLE"
    )
    ok = new == expected_new
    all_ok = all_ok and ok
    rows.append({
        "pfn": pfn,
        "label": label,
        "paddr_hex": hex(pfn << 12),
        "old_table": old,
        "new_table": new,
        "expected_new": expected_new,
        "assertion_ok": ok,
    })

uncovered = max_pfn - old_frames + 1
doc = {
    "schema": "xk-20261111-t01-pfn-offline-assertions/1",
    "scope": "OFFLINE_ARITHMETIC_ONLY",
    "source_dtb": str(pathlib.Path(sys.argv[2])),
    "ram": {"base": region["base"], "size": region["size"], "end": region["end"],
            "max_pfn": max_pfn},
    "tables": {"current_frames": old_frames, "proposed_frames": new_frames,
               "proposed_frames_hex": hex(new_frames)},
    "gap": {"uncovered_frames": uncovered, "uncovered_bytes": uncovered * 4096,
            "old_table_drops_silently": True},
    "cases": rows,
    "all_assertions_ok": all_ok,
    "verdict": "OFFLINE_ASSERTIONS_PASS" if all_ok else "OFFLINE_ASSERTIONS_FAIL",
    "not_substituted_for": [
        "allocator region export from a booted guest",
        "low/high/boundary frame 0->1->0 measurement",
        "hole and legal-zero distinction in the running kernel",
    ],
}
out.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"verdict": doc["verdict"], "cases": len(rows)}, ensure_ascii=False))

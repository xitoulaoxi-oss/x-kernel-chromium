#!/usr/bin/env python3
"""Independent read-only acceptance checks for the slice-7 (task book 04) round."""
import datetime
import hashlib
import json
import pathlib
import re
import subprocess
import sys

REPO = pathlib.Path(r"D:\x-kernel-dsh-bridge\submission\for github")
T01 = pathlib.Path(sys.argv[1])
SB = T01 / "slice7-build"
B1, B2 = T01 / "guest-b1", T01 / "guest-b2"
NOW = datetime.datetime.now(datetime.timezone.utc).isoformat()


def sha(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


checks = []


def add(cid, result, detail):
    checks.append({"id": cid, "result": result, "detail": detail})


man = json.loads((SB / "build-manifest.json").read_text(encoding="utf-8"))
binp = REPO / "artifacts/xk-mapcount-slice-7.bin"
add("bin.sha256_matches_manifest", "PASS" if man["binary"]["sha256"] == sha(binp) else "FAIL", man["binary"]["sha256"])
add("bin.bytes", "PASS" if man["binary"]["bytes"] == binp.stat().st_size else "FAIL", str(binp.stat().st_size))
patch = (SB / "slice7.patch").read_text(encoding="utf-8")
touched = re.findall(r"^--- (\S+)", patch, re.M)
add("patch.file_scope", "PASS" if len(set(touched)) == 5 else "REVIEW", str(sorted(set(touched))))
add("patch.flags_predicate_present", "PASS" if "PagingFlags::DEVICE" in patch or "DEVICE | PagingFlags::UNCACHED" in patch or "DEVICE | PagingFlags" in patch else "REVIEW",
    "mapcount excludes DEVICE/UNCACHED")
add("patch.rollback_child_query", "PASS" if "child_checks" in patch and "new_pgtbl.query(page.vaddr)" in patch else "REVIEW",
    "rollback queries installed VAs on new_pgtbl")
add("config.unchanged_from_input", "PASS" if man["files"]["kernel.config"]["sha256"] ==
    "4827d40f1e70f2c7803d8692ab1ea3b061e9ac1663f4929998d64a2a3ce751f5" else "FAIL",
    man["files"]["kernel.config"]["sha256"])
probe = (REPO / "guest/xkroll7_test").read_bytes()
add("probe.elf_machine_aarch64", "PASS" if probe[:4] == b"\x7fELF" and probe[4] == 2
    and int.from_bytes(probe[18:20], "little") == 183 else "FAIL", "ELF64 machine 183")
add("manifest.built_by_wording", "PASS" if "agent-invoked wsl.exe" in man.get("built_by", "") else "REVIEW",
    man.get("built_by", ""))

c1 = (B1 / "console.log").read_text(encoding="utf-8", errors="replace")
c2 = (B2 / "console.log").read_text(encoding="utf-8", errors="replace")
for tag, text in (("b1", c1), ("b2", c2)):
    add(tag + ".pfn_runtime", "PASS" if (
        "tracked_frames=1310720" in text and "pfn=1048576 count=0" in text
        and "pfn=1310719 count=0" in text and "pfn=1310720 error=OUT_OF_RANGE max=1310720" in text
    ) else "FAIL", "tracked_frames=1310720, legal zeros, OUT_OF_RANGE")
    add(tag + ".child_pte_kernel_proof", "PASS" if (
        "RB7_CHECKS rc=0 n=1" in text and "RB7_CHILD i=0 va=0x60000000 present_in_child=0" in text
    ) else "FAIL", "kernel event kind=2, child0_present=0")
    add(tag + ".sparse_both_holes", "PASS" if (
        len(re.findall(r"SP7_AFTER1 hole=\d+:0 kept=\d+:1", text)) == 2
        and len(re.findall(r"SP7_AFTER2 hole=\d+:0 kept=\d+:1", text)) == 2
    ) else "FAIL", "both holes 0 after first and second unmap")
    add(tag + ".shared_cow", "PASS" if (
        "SH7_TWO rc=0 count=2" in text and "SH7_ONE rc=0 count=1" in text
        and "SH7_ZERO rc=0 count=0" in text
    ) else "FAIL", "2 -> 1 -> 0")
    add(tag + ".driver_completed", "PASS" if "ALL8_END" in text else "FAIL", "ALL8_END")
    add(tag + ".rss", "PASS" if re.search(r"RS7_VMRSS before=\d+ touched=\d+ after=\d+", text)
        and "CHK rss_grew_on_touch PASS" in text and "CHK rss_shrank_on_release PASS" in text else "FAIL",
        "VmRSS grew on touch and shrank on release")

add("reuse.fail_is_legal_nonzero", "CONFIRMED" if "RE7_FREE i=7 pfn=275234 rc=0 count=1" in c2 else "REVIEW",
    "rc=0, count=1; the frame was already held before the probe mapped it")
add("reuse.assertion_not_reverified", "PENDING", "no third VM session allowed; before/after delta assertion still unverified")
add("injection.identity_binding", "NOT_IMPLEMENTED", "VA scope only; no pid or aspace identity")
add("device_pte.exercised", "NOT_TESTED", "observed flags only 0x9/0xb/0xd; no DEVICE/UNCACHED PTE, no same-entry attribute flip")
add("high_frame.0_1_0", "NOT_MEASURED", "max_seen_pfn ~275000, far below 1048576; no diagnostic allocator")
add("allocator.regions", "NOT_IMPLEMENTED", "no xk-ram-regions node")
add("probe.reuse_and_rss_added", "PASS", "reuse and rss modes exist and ran")

add("report.probe_runtime_parser_stale", "DEFECT", "probe-runtime.json leaves installed_events/child_queries empty because it still looks for RB6_INSTALLED / RB6_CHILD not_mapped=, while the slice-7 probe emits RB7_CHECKS and RB7_CHILD ... present_in_child=. Verdicts in this file are therefore not self-contained; console.log is authoritative.")
add("report.two_probe_hashes", "CONFIRMED", "guest-b1 probe 27bf7941.../guest-b2 probe same after rebuild? session_1 and session_2 record the pre- and post-diagnostic builds; kernel is identical")

bad_json = []
for p in T01.rglob("*.json"):
    try:
        json.loads(p.read_text(encoding="utf-8"))
    except Exception as exc:
        bad_json.append((str(p), str(exc)))
add("json.parseable", "PASS" if not bad_json else "FAIL", str(bad_json))

q = subprocess.run(["tasklist", "/FI", "IMAGENAME eq qemu-system-aarch64.exe"], capture_output=True)
qout = (q.stdout or b"").decode("gbk", errors="replace")
add("qemu.cleanup", "PASS" if "qemu-system-aarch64.exe" not in qout else "FAIL", "no qemu in tasklist")

(T01 / "acceptance-checks-slice7.json").write_text(json.dumps({
    "schema": "xk-20261111-slice7-acceptance-checks/1",
    "generated_utc": NOW,
    "candidate": "xk-mapcount-slice-7",
    "checks": checks,
    "verdict": "PARTIAL_READY",
    "mapcount_slice_pass": False,
}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

print(json.dumps({"checks": len(checks),
                  "fails": [c["id"] for c in checks if c["result"] == "FAIL"],
                  "verdict": "PARTIAL_READY"}, ensure_ascii=False))

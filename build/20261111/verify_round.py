#!/usr/bin/env python3
"""Independent read-only acceptance checks for the slice-6 round."""
import datetime
import hashlib
import json
import pathlib
import re
import subprocess
import sys

REPO = pathlib.Path(r"D:\x-kernel-dsh-bridge\submission\for github")
T01 = pathlib.Path(sys.argv[1])
MB = T01 / "manual-build"
A1 = T01 / "guest-a1"
A2 = T01 / "guest-a2"
NOW = datetime.datetime.now(datetime.timezone.utc).isoformat()


def sha(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


checks = []


def add(cid, result, detail):
    checks.append({"id": cid, "result": result, "detail": detail})


man = json.loads((MB / "build-manifest.json").read_text(encoding="utf-8"))
binp = REPO / "artifacts/xk-mapcount-slice-6.bin"
add("bin.sha256_matches_manifest", "PASS" if man["binary"]["sha256"] == sha(binp) else "FAIL",
    man["binary"]["sha256"])
add("bin.bytes", "PASS" if man["binary"]["bytes"] == binp.stat().st_size else "FAIL",
    str(binp.stat().st_size))

patch = (MB / "slice6.patch").read_text(encoding="utf-8")
add("patch.only_two_semantic_lines", "PASS" if (
    'MAX_FRAMES: usize = 0x140000' in patch and 'tracked_frames={MAX_FRAMES}' in patch
    and patch.count("-pub const MAX_FRAMES") == 1 and patch.count("-    let mut out = format!") == 1
) else "FAIL", "MAX_FRAMES 1<<20 -> 0x140000; report() uses the constant")
add("config.unchanged_from_input", "PASS" if man["files"]["kernel.config"]["sha256"] ==
    "4827d40f1e70f2c7803d8692ab1ea3b061e9ac1663f4929998d64a2a3ce751f5" else "FAIL",
    man["files"]["kernel.config"]["sha256"])

probe = (MB / "xkroll6_test").read_bytes()
add("probe.elf_machine_aarch64", "PASS" if probe[:4] == b"\x7fELF" and probe[4] == 2
    and int.from_bytes(probe[18:20], "little") == 183 else "FAIL", "ELF64 machine 183")
add("probe.compile_log_empty", "PASS" if (MB / "probe-build.log").stat().st_size == 0 else "FAIL",
    "no compiler warnings")

c1 = (A1 / "console.log").read_text(encoding="utf-8", errors="replace")
c2 = (A2 / "console.log").read_text(encoding="utf-8", errors="replace")
add("a1.pfn_runtime_pass", "PASS" if (
    "tracked_frames=1310720" in c1 and "pfn=1048576 count=0" in c1
    and "pfn=1310719 count=0" in c1 and "pfn=1310720 error=OUT_OF_RANGE max=1310720" in c1
) else "FAIL", "tracked_frames=1310720, legal zeros, OUT_OF_RANGE")
add("a1.driver_crlf_error", "CONFIRMED" if "illegal option -" in c1 else "MISSING",
    "guest sh rejected set -u\\r; fixture error, not a product defect")
add("a1.uploads_verified", "PASS" if (
    "6d3cb5b493ce6e769102716b7b36e8df0216b578cee28f2e5408b4428cc5933f" in c1
    and "PROBE_EXEC_OK" in c1
) else "FAIL", "probe sha256 matched host manifest; executable bit set")

add("a2.driver_completed", "PASS" if "ALL7_END" in c2 else "FAIL", "ALL7_END present")
checks_a2 = re.findall(r"CHK (\S+) (PASS|FAIL)", c2)
fails_a2 = [n for n, v in checks_a2 if v == "FAIL"]
add("a2.check_counts", "PASS" if len(checks_a2) == 24 and len(fails_a2) == 3 else "FAIL",
    f"24 checks, 3 fails: {fails_a2}")
add("a2.shared_cow", "PASS" if (
    "SH6_TWO rc=0 count=2" in c2 and "SH6_ONE rc=0 count=1" in c2
    and "SH6_ZERO rc=0 count=0" in c2
) else "FAIL", "2 -> 1 -> 0")
add("a2.sparse_hole0", "PASS" if re.search(r"SP6_AFTER1 hole=275547:0 kept=275550:1", c2)
    and re.search(r"SP6_AFTER2 hole=275547:0 kept=275550:1", c2) else "FAIL",
    "hole[0] 1 -> 0 -> 0; kept pages stay 1")
add("a2.sparse_hole1_gap", "GAP_CONFIRMED" if re.search(r"SP6_AFTER1 hole=275546:1 kept=275548:1", c2)
    and re.search(r"SP6_AFTER2 hole=275546:1 kept=275548:1", c2) else "MISSING",
    "hole[1] PFN 275546 stayed 1 after both unmaps")
add("a2.rollback_parent_control", "PASS" if (
    "RB6_FORK_ERR errno=12" in c2 and "RB6_CONTROL status=0" in c2
    and c2.count("CHK parent_count_one PASS") == 4
) else "FAIL", "ENOMEM, 4 parent pages unchanged, control fork ok")
add("a2.child_pte_proof", "NOT_PROVEN" if "RB6_CHILD va=0x60000000 not_mapped=0" in c2 else "UNEXPECTED",
    "userland queried the parent address space; child PTE removal needs a kernel-side query")
add("a2.installed_event_count", "CONFIRMED" if "RB6_INSTALLED n=2" in c2 else "MISSING",
    "event carried two inst slots; inst1_va is zero and was skipped by the probe")

bad_json = []
for p in T01.rglob("*.json"):
    try:
        json.loads(p.read_text(encoding="utf-8"))
    except Exception as exc:
        bad_json.append((str(p), str(exc)))
add("json.parseable", "PASS" if not bad_json else "FAIL", f"{bad_json}")

q = subprocess.run(["tasklist", "/FI", "IMAGENAME eq qemu-system-aarch64.exe"], capture_output=True)
qout = (q.stdout or b"").decode("gbk", errors="replace")
add("qemu.cleanup", "PASS" if "qemu-system-aarch64.exe" not in qout else "FAIL",
    "no qemu-system-aarch64.exe in tasklist")

add("probe.isolation_strength", "WEAK", "ISOLATED_FORK_OK only proves a shell fork succeeded; it did not map the same VA range in a second process before the target consumed the injection")
add("manifest.built_by_wording", "INACCURATE", "manual-build/build-manifest.json says 'user-launched WSL session'; in fact the agent invoked wsl.exe -e bash -lc after the blacklist entry was removed")
add("high_frame_0_1_0", "NOT_MEASURED", "no frame above 4 GiB was mapped and released")
add("device_attribute_predicate", "NOT_IMPLEMENTED", "add/sub still carry no PTE attributes")
add("injection_identity", "NOT_IMPLEMENTED", "still VA-scoped, non-atomic one-shot")
add("rss_and_reuse", "NOT_RUN_THIS_CANDIDATE", "probe has no reuse/rss mode on slice-6")

verdict = "PARTIAL_READY"
(T01 / "acceptance-checks.json").write_text(json.dumps({
    "schema": "xk-20261111-t01-acceptance-checks/1",
    "generated_utc": NOW,
    "candidate": "xk-mapcount-slice-6",
    "checks": checks,
    "verdict": verdict,
    "mapcount_slice_pass": False,
}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

print(json.dumps({
    "checks": len(checks),
    "fails": [c["id"] for c in checks if c["result"] == "FAIL"],
    "verdict": verdict,
}, ensure_ascii=False))

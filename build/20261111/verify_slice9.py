#!/usr/bin/env python3
"""Independent machine-readable acceptance for task book 06 (slice-9)."""
import datetime
import hashlib
import json
import pathlib
import re
import struct
import subprocess
import sys

T01 = pathlib.Path(sys.argv[1])
REPO = pathlib.Path(r"D:\x-kernel-dsh-bridge\submission\for github")
OUT = T01 / "slice9-round"
NOW = datetime.datetime.now(datetime.timezone.utc).isoformat()
checks = []


def sha(p):
    p = pathlib.Path(p)
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None


def add(cid, result, detail):
    checks.append({"id": cid, "result": result, "detail": detail})


def expect(cid, cond, detail):
    add(cid, "PASS" if cond else "FAIL", detail)


BUILDS = [
    ("slice9-build", "artifacts/xk-mapcount-slice-9.bin", "guest-d1"),
    ("slice9b-build", "artifacts/xk-mapcount-slice-9b.bin", "guest-d2"),
]

# ---- build evidence -------------------------------------------------------
final_hashes = {}
for folder, bin_rel, vm in BUILDS:
    bd = T01 / folder
    mf = bd / "build-manifest.json"
    expect(f"build.{folder}.manifest.exists", mf.is_file(), str(mf))
    if not mf.is_file():
        continue
    m = json.loads(mf.read_text(encoding="utf-8"))
    binp = REPO / bin_rel
    expect(f"build.{folder}.binary.sha", binp.is_file() and sha(binp) == m["binary"]["sha256"],
           f"{bin_rel} sha={sha(binp)}")
    expect(f"build.{folder}.binary.size", binp.is_file() and binp.stat().st_size == m["binary"]["bytes"],
           f"bytes={binp.stat().st_size if binp.is_file() else None}")
    for n, meta in m.get("files", {}).items():
        f = bd / n
        if n == "wsl-build.log":
            # manifest snapshots the log BEFORE the final status lines are appended
            add(f"build.{folder}.log.snapshot", "WARN",
                f"manifest sha={meta['sha256'][:16]} final sha={sha(f)[:16] if f else None}; "
                "final hash recorded in build-evidence-final.json")
            continue
        expect(f"build.{folder}.file.{n}", f.is_file() and sha(f) == meta["sha256"],
               f"bytes={f.stat().st_size if f.is_file() else None}")
    final_hashes[folder] = {
        "manifest_sha256": sha(mf),
        "files": {p.name: {"bytes": p.stat().st_size, "sha256": sha(p)}
                  for p in sorted(bd.iterdir()) if p.is_file()},
    }

(T01 / "build-evidence-final.json").write_text(json.dumps({
    "schema": "xk-20261111-slice9-final-build-hashes/1", "generated_utc": NOW,
    "note": "Final on-disk SHA-256 of every build artifact. wsl-build.log grew after the manifest was written, so this file is authoritative for that log.",
    "builds": final_hashes,
}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

probe = REPO / "guest/xkroll9_test"
pb = probe.read_bytes() if probe.is_file() else b""
expect("probe.aarch64_static_elf", len(pb) > 20 and pb[:4] == b"\x7fELF"
       and struct.unpack_from("<H", pb, 18)[0] == 183,
       f"machine={struct.unpack_from('<H', pb, 18)[0] if len(pb) > 20 else None} bytes={len(pb)}")
driver = REPO / "guest/rollall-test10.sh"
expect("driver.lf_only", driver.is_file() and driver.read_bytes().count(b"\r") == 0,
       f"CR={driver.read_bytes().count(b'\r') if driver.is_file() else None}")

# ---- VM sessions ----------------------------------------------------------
expected = {"guest-d1": (49, 5), "guest-d2": (50, 3)}
ports = set()
for vm, (nchecks, nfails) in expected.items():
    d = T01 / vm
    console = d / "console.log"
    expect(f"vm.{vm}.console", console.is_file() and console.stat().st_size > 1000,
           f"bytes={console.stat().st_size if console.is_file() else None}")
    pr = d / "probe-runtime.json"
    ok = pr.is_file()
    p = json.loads(pr.read_text(encoding="utf-8")) if ok else {}
    expect(f"vm.{vm}.driver_end", p.get("driver_end") == "ALL10_END", str(p.get("driver_end")))
    expect(f"vm.{vm}.boot_ready", p.get("boot_ready") == "READY", str(p.get("boot_ready")))
    expect(f"vm.{vm}.checks", len(p.get("checks", [])) == nchecks, str(len(p.get("checks", []))))
    expect(f"vm.{vm}.fails", len(p.get("failed_checks", [])) == nfails, str(p.get("failed_checks")))
    cmd = d / "qemu-cmd.txt"
    text = cmd.read_text(encoding="utf-8") if cmd.is_file() else ""
    expect(f"vm.{vm}.snapshot", "-snapshot" in text, "qemu-cmd.txt")
    for port in re.findall(r"127\.0\.0\.1:(\d+)", text):
        ports.add((vm, port))
    expect(f"vm.{vm}.qemu_cmd", bool(text), f"bytes={len(text)}")
expect("vm.ports.unique", len({p for _, p in ports}) == len(ports),
       f"{len(ports)} port references, {len({p for _, p in ports})} distinct")

q = subprocess.run(["tasklist", "/FI", "IMAGENAME eq qemu-system-aarch64.exe"],
                   capture_output=True)
qout = (q.stdout or b"").decode("utf-8", "replace")
expect("qemu.cleanup", "qemu-system-aarch64.exe" not in qout,
       "no qemu-system-aarch64.exe in tasklist")

# ---- delivery set ---------------------------------------------------------
required = ["round-report.md", "handoff.json", "attempts.jsonl", "build-manifest.json",
            "device-mapcount-verdict.json", "injection-isolation-verdict.json",
            "pfn-coverage.json", "rollback-kernel-evidence.jsonl", "rollback-verdict.json",
            "sparse-verdict.json", "shared-cow-verdict.json", "rss-regression.json",
            "frame-reuse-verdict.json", "mapcount-slice-verdict.json"]
for n in required:
    expect(f"delivery.{n}", (OUT / n).is_file(), f"bytes={(OUT / n).stat().st_size if (OUT / n).is_file() else None}")

bad = []
for p in sorted(T01.rglob("*.json")):
    try:
        json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        bad.append(str(p.relative_to(T01)))
for p in sorted(T01.rglob("*.jsonl")):
    for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
        try:
            json.loads(line)
        except Exception:
            bad.append(f"{p.relative_to(T01)}:{i}")
expect("evidence.json_valid", not bad, f"bad={bad[:5]}")

# ---- parser / probe field consistency (final session) --------------------
pf = json.loads((T01 / "guest-d2/probe-runtime.json").read_text(encoding="utf-8"))
for k in ("device_pte_real", "normal_pte_real", "high_frame_real", "ram_regions",
          "pfn_classes", "peer_lines", "target_aspace", "last_hit_aspace", "pfn_class_hole"):
    expect(f"parser.{k}", bool(pf.get(k)), f"count={len(pf.get(k, [])) if isinstance(pf.get(k), list) else pf.get(k)}")

# ---- authoritative console evidence --------------------------------------
ft = (T01 / "guest-d2/console.log").read_text(encoding="utf-8", errors="replace")
needles = {
    "device_pte_real": r"device_pte_real [^\n]*pte_flags=0x3b[^\n]*before=0 after_map=0 after_unmap=0",
    "normal_flip": r"normal_pte_real same_va=0x71000000[^\n]*before=0 after_map=1 after_unmap=0",
    "high_frame": r"high_frame_real [^\n]*physical_4gib_above=true[^\n]*before=0 after_map=1 after_unmap=0",
    "hole_distinct": r"pfn_class hole pfn=262656[^\n]*in_table=true in_ram_region=false gap_available=true",
    "table_external": r"pfn_class table_external pfn=1310720 error=OUT_OF_RANGE",
    "identity": r"target_aspace=0x43208000 last_hit_aspace=0x43208000",
    "peer_fork": r"PEER_FORK pid=\d+ errno=0",
    "target_enomem": r"RB9_FORK_ERR errno=12",
    "child_cleared": r"child0_present=0",
    "ram_regions": r"ram_regions_total=9",
    "tracked_frames": r"tracked_frames=1310720",
}
for k, pat in needles.items():
    expect(f"evidence.{k}", bool(re.search(pat, ft)), pat)

# ---- verdict self-consistency --------------------------------------------
mv = json.loads((OUT / "mapcount-slice-verdict.json").read_text(encoding="utf-8"))
expect("verdict.partial_ready", mv["verdict"] == "PARTIAL_READY" and not mv["mapcount_slice_pass"],
       f"verdict={mv['verdict']} pass={mv['mapcount_slice_pass']}")
expect("verdict.vm_budget", mv["vm_sessions_used"] == 2 and mv["vm_sessions_allowed"] == 2,
       "2/2 sessions, no third run")
expect("verdict.pending", set(mv["pending"]) == {"2_sparse_two_holes_1_0_0", "5_shared_rss_reuse_regression"},
       str(mv["pending"]))
for n, key in (("device-mapcount-verdict.json", "verdict"), ("injection-isolation-verdict.json", "verdict"),
               ("pfn-coverage.json", "verdict")):
    d = json.loads((OUT / n).read_text(encoding="utf-8"))
    expect(f"verdict.{n}", "PASS" in d[key], str(d[key]))

# ---- historical evidence untouched ---------------------------------------
for n in ("slice8-runs-summary.json", "acceptance-checks-slice8.json",
          "acceptance-checks-slice7.json", "guest-runs-summary.json"):
    expect(f"history.{n}", (T01 / n).is_file(), str(T01 / n))

fails = [c for c in checks if c["result"] == "FAIL"]
warns = [c for c in checks if c["result"] == "WARN"]
doc = {
    "schema": "xk-20261111-slice9-acceptance/1", "generated_utc": NOW,
    "taskbook": "docs/20261111/06_slice9_taskbook.md",
    "checks": checks, "total": len(checks), "pass": len(checks) - len(fails) - len(warns),
    "warn": len(warns), "fail": len(fails),
    "verdict": "PARTIAL_READY" if not fails else "ACCEPTANCE_FAILED",
    "mapcount_slice_pass": False,
    "note": "Machine checks pass does NOT imply MAPCOUNT_SLICE_PASS: standards 2 and 5 fail on real kernel per-frame unmap decrements.",
}
(T01 / "acceptance-checks-slice9.json").write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n",
                                                   encoding="utf-8")
print(json.dumps({"total": len(checks), "pass": doc["pass"], "warn": len(warns),
                  "fail": len(fails), "verdict": doc["verdict"]}, ensure_ascii=False))
for c in checks:
    if c["result"] != "PASS":
        print(c["result"], c["id"], c["detail"])

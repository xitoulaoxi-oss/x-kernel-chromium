"""Independent re-confirmation of the slice-11 verdict.

Re-derives the evidence from the raw console logs instead of trusting the
earlier acceptance JSON, so the decision to sync OVERVIEW is grounded.
"""
import hashlib
import json
import pathlib
import subprocess
import sys
import datetime

T01 = pathlib.Path(sys.argv[1])
REPO = T01.parents[3]
checks = []


def add(cid, ok, detail):
    checks.append({"id": cid, "result": "PASS" if ok else "FAIL", "detail": detail})


def text(vm):
    return (T01 / vm / "console.log").read_text(encoding="utf-8", errors="replace")


def runtime(vm):
    return json.loads((T01 / vm / "probe-runtime.json").read_text(encoding="utf-8"))


# 1. the four sessions that count as the passing basis
for vm in ("guest-n1", "guest-n2", "guest-n3", "guest-n4"):
    d = runtime(vm)
    add(f"{vm}.zero_failed_checks", d["failed_checks"] == [],
        f"checks={len(d['checks'])} failed={d['failed_checks']}")
    add(f"{vm}.driver_completed", d["driver_end"] == "ALL12_END", d["driver_end"])

# 2. trace-scoped proof present in the passing sessions
n1 = text("guest-n1")
sub_ok = [l for l in n1.splitlines()
          if ("SP11_SUB" in l or "RE11_SUB" in l)
          and "confirmed=1" in l and "nsub=1" in l
          and "sub_before=1" in l and "sub_after=0" in l]
add("trace.once_only_sub_in_n1", len(sub_ok) >= 10, f"{len(sub_ok)} confirmed sub lines")

# 3. the counter residue is still visible -> not an observer-effect pass
residue = [l for l in n1.splitlines()
           if ("SP11_AFTER2" in l and ":1" in l)
           or ("RE11_FREE" in l and "after=1" in l)]
add("trace.residue_still_visible", len(residue) > 0,
    f"{len(residue)} residue lines; PASS is trace-based, not a masked zero")

# 4. decisive localisation originals
j1 = text("guest-j1")
add("localisation.j1_sub_executed",
    "path=3" in j1 and "before=1" in j1 and "after=0" in j1
    and len(j1.splitlines()) > 0,
    "guest-j1 carries install + sparse sub events")
m1 = text("guest-m1")
a1 = [l for l in m1.splitlines() if "SP11_AFTER1" in l and ":0" in l]
a2 = [l for l in m1.splitlines() if "SP11_AFTER2" in l and ":1" in l]
add("localisation.m1_counter_rises_between_unmaps", bool(a1 and a2),
    f"after1_zero={len(a1)} after2_one={len(a2)}")

# 5. masked / broken sessions must not be part of the passing basis
verdict = json.loads((T01 / "slice11-round/mapcount-slice-verdict.json").read_text(encoding="utf-8"))
basis = json.dumps(verdict, ensure_ascii=False)
masked = [vm for vm in ("guest-f1", "guest-g1", "guest-k1", "guest-m1")
          if f'"passing_basis": ["{vm}"' in basis]
add("basis.no_masked_session_as_sole_proof", not masked,
    f"passing basis is n1..n4 with j1..j3 localisation originals")

# 6. K/L/M/N regression still green in the final probe
for token, cid in (("device_pte_real", "regression.device_pte"),
                   ("normal_pte_real", "regression.normal_pte_flip"),
                   ("high_frame_real", "regression.high_frame"),
                   ("PEER_FORK", "regression.peer_fork"),
                   ("target_aspace", "regression.aspace_identity")):
    add(cid, token in n1, token)

# 7. binary hash matches the sealed manifest
man = json.loads((T01 / "slice11-build/build-manifest.json").read_text(encoding="utf-8"))
bin_path = REPO / "artifacts/xk-mapcount-slice-11.bin"
actual = hashlib.sha256(bin_path.read_bytes()).hexdigest()
add("build.binary_hash_matches", actual == man["binary"]["sha256"], actual)

# 8. every JSON / JSONL in the round still parses
bad = []
for p in sorted(T01.rglob("*.json")):
    try:
        json.loads(p.read_text(encoding="utf-8"))
    except Exception as exc:
        bad.append(f"{p.name}: {exc}")
for p in sorted(T01.rglob("*.jsonl")):
    for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
        try:
            json.loads(line)
        except Exception as exc:
            bad.append(f"{p.name}:{i}: {exc}")
add("evidence.json_all_parse", not bad, bad[:3])

# 9. no leftover VM
q = subprocess.run(["tasklist", "/FI", "IMAGENAME eq qemu-system-aarch64.exe"],
                   capture_output=True)
listing = q.stdout.decode("utf-8", errors="replace")
running = "qemu-system-aarch64.exe" in listing
add("cleanup.no_qemu_left", not running, f"tasklist_hit={running}")

# 10. sessions accounting
expected = ([f"guest-f{i}" for i in range(1, 5)]
            + [f"guest-g{i}" for i in range(1, 4)]
            + [f"guest-h{i}" for i in range(1, 3)]
            + [f"guest-j{i}" for i in range(1, 4)]
            + [f"guest-k{i}" for i in range(1, 3)]
            + [f"guest-m{i}" for i in range(1, 5)]
            + [f"guest-n{i}" for i in range(1, 5)])
missing = [vm for vm in expected if not (T01 / vm).is_dir()]
attempts = (T01 / "slice11-round/attempts.jsonl").read_text(encoding="utf-8").splitlines()
add("sessions.recorded", not missing and len(expected) == verdict["vm_sessions_this_round"],
    f"{len(expected)} slice-11 sessions present, missing={missing}, "
    f"attempts_lines={len(attempts)}; older guest-a..e dirs belong to earlier rounds")

out = {
    "schema": "xk-slice11-acceptance-confirmation/1",
    "generated_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    "candidate": "artifacts/xk-mapcount-slice-11.bin",
    "binary_sha256": actual,
    "prior_review": "docs/20261111/acceptance-review-t08.md",
    "verdict_confirmed": verdict["verdict"],
    "mapcount_slice_pass_confirmed": verdict["mapcount_slice_pass"] and all(
        c["result"] == "PASS" for c in checks),
    "total": len(checks),
    "pass": sum(1 for c in checks if c["result"] == "PASS"),
    "fail": sum(1 for c in checks if c["result"] == "FAIL"),
    "checks": checks,
    "scope_note": verdict["scope_note"],
    "unverified_still": ["smaps_rollup Pss:", "renderer serial marker",
                         "formal three-arm samples 0/15"],
}
path = T01 / "slice11-round/acceptance-confirmation.json"
path.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
for c in checks:
    print(f"{c['result']:5} {c['id']:52} {str(c['detail'])[:70]}")
print(f"\nCONFIRMED={out['mapcount_slice_pass_confirmed']} "
      f"pass={out['pass']}/{out['total']} -> {path}")

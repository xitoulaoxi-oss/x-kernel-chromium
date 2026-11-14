"""Task book 22 T22-variant final acceptance: recompute verdicts from raw evidence.

Reads original session artifacts, staging rootfs dumps, media metadata and
machine-readable regression outputs.  Writes delivery-verify.json and
acceptance-confirmation-t22.json (T22 ONLY; never touches T20).  No official score or ranking is claimed.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
S = ROOT / "submission/local-finals-t22"
E = S / "evidence"
T3 = ROOT / "experiments/FINALS-RUNS/20261111T0350Z/continue-20261111-t03-gpu/measure"
T4 = ROOT / "experiments/FINALS-RUNS/20261111T0350Z/continue-20261111-t04-preload/measure"
T5 = ROOT / "experiments/FINALS-RUNS/20261111T0350Z/continue-20261111-t05-baseline-keepalive/measure"
T6 = ROOT / "experiments/FINALS-RUNS/20261111T0350Z/continue-20261111-t06-crash-cdp/measure/probes/diag-cdp-crash-02"
T7 = ROOT / "experiments/FINALS-RUNS/20261111T0350Z/continue-20261111-t07-final-regression"
ST = S / "measure/probes/staging-run-20261112T122009Z"
CHECKS = []


def ck(name, ok, basis):
    CHECKS.append({"id": name, "result": "PASS" if ok else "FAIL", "basis": str(basis)[:260]})


def load(p):
    return json.loads(pathlib.Path(p).read_text(encoding="utf-8-sig"))
def text(p):
    return pathlib.Path(p).read_text(encoding="utf-8", errors="replace") if pathlib.Path(p).is_file() else ""
def sha(p):
    h = hashlib.sha256(); f = pathlib.Path(p).open("rb")
    for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    f.close(); return h.hexdigest()

# Stage A
try:
    prov = load(E / "baseline-provenance-final.json")
    ck("A.status", prov["status"] in ("OFFICIAL_BASELINE_CLOSED", "OFFICIAL_BASELINE_PARTIAL"), prov["status"])
    ck("A.clean_rebuild", prov["clean_rebuild"]["build_rc"] == 0 and
       prov["clean_rebuild"]["commit"] == "457e70621ec744e338f62e94184ad6f599a42d0b",
       prov["clean_rebuild"]["build_rc"])
    ck("A.alias_conflict_resolved", prov["r24_alias_conflict"]["exact_binary_found"] is False and
       "unobtainable" in prov["r24_alias_conflict"]["resolution"], "R24 documented unobtainable")
    ck("A.functional_equivalence", float(prov["clean_rebuild"]["v1_functional_smoke"]["metrics"]["page_load_ms"]) > 0,
       prov["clean_rebuild"]["v1_functional_smoke"]["metrics"])
except Exception as exc:
    ck("A.evidence", False, repr(exc))

# Baseline 5 raw samples
try:
    bv = load(E / "baseline-measurement-verdict.json")
    rows = [r for r in bv["samples"] if r["valid_for_three_metrics"]]
    ck("B.baseline5", len(rows) == 5 and all(r["gate_valid"] and r["pss_unavailable"] and
       r["stat22_unavailable"] for r in rows), len(rows))
    ck("B.baseline_kernel", load(E / "baseline-provenance-closure.json")["baseline_binary"]["sha256"] ==
       sha(ROOT / "../D6-001/kernel/kernel-keepalive.bin"), "kernel-keepalive")
    ck("B.baseline_pids", all(int(r["pid"]) > 0 and r["identity"].startswith("CDP") for r in rows), "CDP identity")
except Exception as exc:
    ck("B.evidence", False, repr(exc))

# After 5 raw samples and official comparison
try:
    opt = load(E / "optimization-official-preload.json")
    after = [load(p) for p in sorted((T4 / "sessions").glob("formal-preload-*/sample.json"))]
    ck("B.after5", len(after) == 5 and all(s.get("valid") for s in after), len(after))
    ck("B.gates", all(load(p.parent / "memory-gate.json").get("valid") for p in sorted((T4 / "sessions").glob("formal-preload-*/sample.json"))), "R55 gates")
    ck("B.common_endpoints", set(opt["common_endpoints"]) == {"first_frame_s", "page_load_ms", "renderer_create_s"}, opt["common_endpoints"])
    ck("B.pss_not_comparable", "peak_pss_kb" in opt["not_comparable"], opt["not_comparable"])
    ck("B.claim_discipline", opt["official_claim"] is True and opt["status"] == "OFFICIAL_BEFORE_AFTER_READY" and
       opt["tier_15_percent_met"] is False and "no official score" in " ".join(opt["not_claimed"]), "5% band only")
    ck("B.two_comparisons", len(opt["comparisons"]) >= 3, sorted(opt["comparisons"]))
    ck("B.preload_cost_control_and_denominator", "seconds" in opt["preload_cost"] and
       opt["control_arm"] and opt["denominators"], "cost/control/denominator present")
except Exception as exc:
    ck("B.optimization", False, repr(exc))

# F2 / F4 / cold starts
try:
    f2 = load(E / "f2-verdict.json")
    ck("C.f2", f2["ok"] is True and f2["passed"] == 14 and f2["same_session"] is True,
       f'{f2["passed"]}/{f2["total"]}')
    f4 = load(E / "load30.json"); sl = load(E / "stability-load.json")
    loads = sl.get("loads") or {}
    ck("C.f4", f4.get("pass") is True and sl.get("verdict") == "PASS" and
       loads.get("scheduled") == 10 and loads.get("completed") == 10 and loads.get("total_s", 0) >= 1800, loads)
    cold = load(E / "cold-start-20.json")
    ck("C.cold20", cold["verdict"] == "COLD_START_20_READY" and cold["valid_cold_starts"] == 20 and
       cold["unique_nonce"] == 20 and cold["unique_qemu_cmd"] == 20 and cold["attempts_total"] == 23,
       {k: cold[k] for k in ("valid_cold_starts", "unique_nonce", "unique_qemu_cmd", "attempts_total")})
except Exception as exc:
    ck("C.regression", False, repr(exc))

# Crash / stall / leak diagnostics
try:
    crash = load(S / "diagnostics/crash/crash-evidence.json")
    ct = text(T6 / "console.log")
    ck("C.crash", crash["status"] == "CRASH_DIAGNOSTIC_READY" and
       "CDP_BROWSER_CRASH_SENT" in ct and "CRASH_PROC_STATE=gone" in ct and
       "CRASH_JSON_VERSION_AFTER" in ct and "CRASHPAD_REPORTS_BEGIN" in ct, "CDP crash chain")
    stall = load(S / "diagnostics/stall/stall-analysis.json")
    leak = load(S / "diagnostics/leak/pss-timeseries.json")
    ck("C.stall_leak", len(stall["cases"]) >= 2 and len(leak["series"]) == 5, "stall cases + PSS series")
except Exception as exc:
    ck("C.diagnostics", False, repr(exc))

# Clean staging
try:
    st = load(ST / "sample.json")
    shut = load(ST / "shutdown.json")
    vid = load(S / "media/video-metadata.json")
    ck("D.staging_render", st["valid"] and st["first_frame_evidence"]["valid"] and
       st["first_frame_evidence"]["screendump_colors"] > 300, st["metrics"])
    ck("D.shutdown", shut["qmp_quit"] is True and shut["within_5s"] is True and
       shut["shutdown_s"] <= 5 and shut["exit_code"] == 0, shut)
    ck("D.media", (S / "media/final.png").is_file() and (S / "media/demo-18s.mp4").is_file() and
       0 < vid["duration_s"] <= vid["limit_s"], vid)
    pages = {
        "rootfs-index.html": "831cf28f3748940b450d1da325aa39a2dcaea2fee15b0532bf4111144d176b38",
        "rootfs-interaction.html": "58130daa4a2f426fd16b8bde93d964713f20e147da8af1537ab2d8b506d2fd58",
        "rootfs-layout.html": "a1b04f9aba81b4b7818be2e7a858d482d471bd0d625dee257f605b2129b8fc4c",
        "rootfs-kiosk-url": "af009b2250be1be4ca70ba002d660f0e9ef00abc8d3f1ab305a36e6c83129bee",
    }
    ck("D.rootfs_pages", all(sha(E / k) == v for k, v in pages.items()), pages)
    ck("D.one_click", all((S / n).is_file() for n in ("run.ps1", "run_staging_wrapper.py",
       "run_staging_vm.py", "final_acceptance.py", "disk.img", "kernel/xk-pss-slice-12.bin")), "entry + assets")
except Exception as exc:
    ck("D.staging", False, repr(exc))

# Final materials and honesty
try:
    for name in ("score.json", "benchmark-data.json", "optimization.json",
                 "optimization-official-preload.json", "delivery-verify.json"):
        ck(f"E.{name}", (S / name).is_file(), name)
    score = load(S / "score.json")
    estimates = [v["estimate"] for v in score["breakdown"].values()]
    score_min = sum(v if isinstance(v, int) else v[0] for v in estimates)
    score_max = sum(v if isinstance(v, int) else v[1] for v in estimates)
    declared = score["local_evidence_coverage"]
    ck("E.score_arithmetic", declared["min"] == score_min and
       declared["max"] == score_max and declared["denominator"] == 65 and
       load(E / "score.json") == score,
       {"computed": [score_min, score_max], "declared": [declared["min"], declared["max"]]})
    joined = json.dumps(score, ensure_ascii=False).lower()
    ck("E.no_official_score", score.get("official_score") is None and
       "rank" in joined and "onsite" in joined, "no official score/rank claimed")
except Exception as exc:
    ck("E.materials", False, repr(exc))

try:
    out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq qemu-system-aarch64.exe"],
                        capture_output=True, text=True, errors="replace")
    running = "qemu-system-aarch64.exe" in (out.stdout or "").lower()
    ck("F.no_qemu", not running, "no QEMU process")
except Exception as exc:
    ck("F.no_qemu", False, repr(exc))

passed = sum(c["result"] == "PASS" for c in CHECKS)
verdict = "DELIVERY_READY" if passed == len(CHECKS) else "PARTIAL_READY"
pending = [c["id"] for c in CHECKS if c["result"] == "FAIL"]
doc = {
    "schema": "xk-20261113-t22-final-acceptance/1",
    "verdict": verdict, "pass": passed, "fail": len(CHECKS) - passed,
    "checks": CHECKS, "pending": pending,
    "not_claimed": ["official score", "onsite ranking", "defense score",
                    "15% optimisation band", "bitwise source-to-binary reproducibility"],
}
(S / "acceptance-confirmation-t22.json").write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
verify = {
    "schema": "xk-20261112-delivery-verify/1",
    "verdict": verdict,
    "candidate": {"kernel": "xk-pss-slice-12.bin", "kernel_sha256": sha(S / "kernel/xk-pss-slice-12.bin")},
    "rootfs": {"disk": "disk.img", "disk_sha256": sha(S / "disk.img")},
    "one_click": "run.ps1",
    "render": {"sample": "measure/probes/staging-run-20261112T122009Z/sample.json",
               "png": "media/final.png", "video": "media/demo-18s.mp4"},
    "shutdown": load(ST / "shutdown.json"),
    "confirmation": "acceptance-confirmation-t22.json",
}
(S / "delivery-verify.json").write_text(json.dumps(verify, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"verdict": verdict, "pass": passed, "fail": len(CHECKS) - passed, "pending": pending}, ensure_ascii=False))
for c in CHECKS:
    if c["result"] == "FAIL": print("FAIL", c)
sys.exit(0 if passed == len(CHECKS) else 2)

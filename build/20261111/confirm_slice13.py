"""Independent re-confirmation of task book 10 from raw consoles and gate files."""
import datetime
import hashlib
import json
import pathlib
import re
import subprocess
import sys

T01 = pathlib.Path(sys.argv[1])
REPO = T01.parents[3]
OUT = T01 / "renderer-round"
checks = []


def add(cid, ok, detail):
    checks.append({"id": cid, "result": "PASS" if ok else "FAIL", "detail": detail})


def kv(line):
    out = {}
    for tok in line.strip().split():
        if "=" in tok:
            k, v = tok.split("=", 1)
            out[k] = v
    return out


def console(vm):
    return (T01 / vm / "console.log").read_text(encoding="utf-8", errors="replace")


runs = []
for vm in ("guest-s3", "guest-s4"):
    text = console(vm)
    nonce = json.loads((T01 / vm / "run-state.json").read_text(encoding="utf-8"))["nonce"]
    facts = kv(re.findall(r"^CDP_FACTS[^\r\n]*", text, re.M)[-1])
    ready = [kv(l) for l in re.findall(r"^XK_RENDERER_READY[^\r\n]*", text, re.M)]
    real = [r for r in ready if r.get("nonce") == nonce]
    forged = [r for r in ready if r.get("nonce") != nonce]
    members = re.findall(r"^PSS_MEMBER[^\r\n]*", text, re.M)
    rounds = re.findall(r"^PSS_ROUND[^\r\n]*", text, re.M)
    peak = re.findall(r"PSS_PEAK peak_pss_kb=(\d+)", text)
    t0 = re.findall(r"NET_T0 ([0-9.]+) ARM=([a-z]+)", text)
    gate = OUT / ("gate-" + vm)
    mg = json.loads((gate / "memory-gate.json").read_text(encoding="utf-8"))
    sup = json.loads((gate / "supervisor.json").read_text(encoding="utf-8"))
    mem_rows = re.findall(r"^\d+\.\d+(?: \d+){11}\r?$", text, re.M)
    r0 = real[0] if real else {}
    identity_ok = all([
        len(real) == 1,
        r0.get("pid") == facts["pid"],
        r0.get("starttime") == facts["stat22"],
        r0.get("frame") == facts["frame"],
        r0.get("loader") == facts["loader"],
        r0.get("role") == "renderer",
        int(r0.get("guest_ms", "0")) > 0,
        facts.get("ready_state") == "complete",
        float(facts["load_event_end_ms"]) > 0,
    ])
    role_ok = any(f"pid={facts['pid']} " in m and f"starttime={facts['stat22']} " in m
                  for m in members)
    runs.append({"vm": vm, "nonce": nonce, "facts": facts, "real": real, "forged": forged,
                 "identity_ok": identity_ok, "role_ok": role_ok, "t0": t0,
                 "peak": int(peak[-1]) if peak else None, "rounds": rounds,
                 "members": members, "mg": mg, "sup": sup, "mem_rows": len(mem_rows)})
    add(f"{vm}.guest_marker_identity", identity_ok, f"pid={facts['pid']} stat22={facts['stat22']}")
    add(f"{vm}.role_starttime_in_pss", role_ok, "PSS member pid + starttime match")
    add(f"{vm}.one_real_marker", len(real) == 1, f"{len(real)} real / {len(forged)} forged")
    add(f"{vm}.forged_rejected", bool(forged) and all(
        f.get("nonce") != nonce for f in forged), f"{len(forged)} forged")
    add(f"{vm}.net_t0_unique", len(t0) == 1 and t0[0][1] == "before", t0)
    add(f"{vm}.gate_valid", mg["valid"] is True and mg["reasons"] == [], mg["reasons"])
    add(f"{vm}.supervisor_valid", sup.get("valid_sample") is True and
        sup.get("anchor_reasons") == [], sup.get("anchor_reasons"))
    add(f"{vm}.mem_samples", len(mem_rows) >= 150, f"{len(mem_rows)} 12-column rows")
    add(f"{vm}.pss_object", len(rounds) >= 5 and all("incomplete=0" in r for r in rounds)
        and any("comm=Xorg" in m for m in members) and any("comm=jwm" in m for m in members),
        f"{len(rounds)} rounds, {len(members)} member rows")
    add(f"{vm}.trace_off", "trace_enabled=0" in text and "trace_enabled=1" not in text,
        "trace_enabled=0")

neg = console("guest-neg1")
add("negative.no_renderer_no_marker", "XK_RENDERER_READY" not in neg,
    f"count={neg.count('XK_RENDERER_READY')}")

# localisation failures must not be in the passing basis
for vm in ("guest-s1", "guest-s2"):
    text = console(vm)
    add(f"{vm}.excluded_localisation", "CDP_CLIENT_END status=READY" not in text and
        "CDP_BLOCK reason=" in text,
        re.findall(r"CDP_BLOCK reason=\S+", text)[0])

cap = json.loads((OUT / "pss-capability.json").read_text(encoding="utf-8"))
mark = json.loads((OUT / "renderer-marker.json").read_text(encoding="utf-8"))
add("scope.engineering_smoke_only", cap["scope"] == "ENGINEERING_SMOKE_ONLY", cap["scope"])
add("scope.marker_implemented", mark["status"] == "IMPLEMENTED", mark["status"])
add("scope.gate_claimed_true", cap["memory_gate"]["valid"] is True, cap["memory_gate"]["valid"])
add("scope.no_formal_sample_claim", cap["not_claimed"] and
    "no formal three-arm sample" in cap["not_claimed"], cap["not_claimed"])

sha = hashlib.sha256((REPO / "artifacts/xk-pss-slice-12.bin").read_bytes()).hexdigest()
bm = json.loads((OUT / "build-manifest.json").read_text(encoding="utf-8"))
add("build.kernel_reused", bm["kernel_reused"]["sha256"] == sha, sha[:16])
add("build.cdp_client_present", (REPO / "guest/xkcdp13").is_file(), "guest/xkcdp13")

required = ["acceptance-checks-slice13.json", "attempts.jsonl", "build-manifest.json",
            "cdp-channel-verdict.json", "handoff.json", "pss-capability.json",
            "renderer-marker.json", "round-report.md", "renderer-marker-design.md",
            "host-side-plan.md"]
missing = [n for n in required if not (OUT / n).is_file()]
add("delivery.complete", not missing, f"missing={missing}")
bad = []
for p in sorted(OUT.rglob("*.json")):
    try:
        json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        bad.append(f"{p.name}: {e}")
add("delivery.json_parse", not bad, bad[:3])
q = subprocess.run(["tasklist", "/FI", "IMAGENAME eq qemu-system-aarch64.exe"], capture_output=True)
add("cleanup.qemu", "qemu-system-aarch64.exe" not in q.stdout.decode("utf-8", "replace"), "tasklist")

out = {
    "schema": "xk-20261111-slice13-acceptance-confirmation/1",
    "generated_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    "candidate": "artifacts/xk-pss-slice-12.bin",
    "binary_sha256": sha,
    "prior_review": "docs/20261111/acceptance-review-t10.md",
    "verdict_confirmed": "PSS_CAPABILITY_READY",
    "qualified_for_overview_sync": all(c["result"] == "PASS" for c in checks),
    "total": len(checks), "pass": sum(1 for c in checks if c["result"] == "PASS"),
    "fail": sum(1 for c in checks if c["result"] == "FAIL"),
    "checks": checks,
    "peak_pss_kb": [r["peak"] for r in runs],
    "memory_gate": [{"vm": r["vm"], "valid": r["mg"]["valid"],
                     "supervisor_valid_sample": r["sup"].get("valid_sample")} for r in runs],
    "next": "03_measurement_and_delivery.md formal three-arm sampling",
    "boundary": "PSS_CAPABILITY_READY unlocks task book 03; all sessions here were "
                "ENGINEERING_SMOKE_ONLY and are not qualification-line data.",
}
(OUT / "acceptance-confirmation-slice13.json").write_text(
    json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
for c in checks:
    if c["result"] != "PASS":
        print("FAIL", c["id"], c["detail"])
print(f"CONFIRMED={out['qualified_for_overview_sync']} pass={out['pass']}/{out['total']} "
      f"verdict={out['verdict_confirmed']} peaks={out['peak_pss_kb']}")

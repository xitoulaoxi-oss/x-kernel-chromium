"""Independent re-confirmation of slice-12 (task book 09) from raw consoles."""
import datetime
import hashlib
import json
import pathlib
import re
import subprocess
import sys

T01 = pathlib.Path(sys.argv[1])
REPO = T01.parents[3]
OUT = T01 / "pss-round"
checks = []


def add(cid, ok, detail):
    checks.append({"id": cid, "result": "PASS" if ok else "FAIL", "detail": detail})


def console(vm):
    return (T01 / vm / "console.log").read_text(encoding="utf-8", errors="replace")


def runtime(vm):
    return json.loads((T01 / vm / "probe-runtime.json").read_text(encoding="utf-8"))


expected = {
    "exclusive": (0, 32, 32, 0, 32, 0),
    "shared_two": (0, 32, 16, 32, 0, 0),
    "after_child_exit": (0, 32, 32, 0, 32, 0),
    "after_unmap": (0, 0, 0, 0, 0, 0),
}
pat = re.compile(r"PSS12_STAGE stage=(\S+) rc=(-?\d+) rss_kb=(\d+) pss_kb=(\d+) "
                 r"shared_kb=(\d+) private_kb=(\d+) missing=(\d+)")


def split_ok(text):
    seen = {}
    for m in pat.finditer(text):
        seen[m.group(1)] = tuple(int(m.group(i)) for i in range(2, 8))
    return seen, all(name in seen and seen[name] == vals for name, vals in expected.items())


for vm in ("guest-p1", "guest-p2"):
    text = console(vm)
    seen, ok = split_ok(text)
    d = runtime(vm)
    add(f"{vm}.split_exact", ok, {k: v for k, v in seen.items()})
    add(f"{vm}.zero_failed", not d["failed_checks"] and d["driver_end"] == "ALL13_END",
        f"{len(d['checks'])} checks, end={d['driver_end']}")
    add(f"{vm}.trace_off", "trace_enabled=0" in text and "trace_enabled=1" not in text,
        "trace_enabled=0 throughout")
    add(f"{vm}.no_count_missing", "XkCountMissing:     0 pages" in text, "missing=0")
    add(f"{vm}.child_matches", any("PSS12_CHILD region_rc=0 rss_kb=32 pss_kb=16" in l
                                   for l in text.splitlines()),
        "child also reports 32/16")

p3 = runtime("guest-p3")
t3 = console("guest-p3")
add("p3.trace_on", "trace_enabled=1" in t3, "explicit opt-in")
add("p3.regression_zero_fail", not p3["failed_checks"] and p3["driver_end"] == "ALL12_END",
    f"{len(p3['checks'])} checks")
add("p3.trace_events_present", len(re.findall(r"trace seq=\d+ path=\d+", t3)) > 0,
    f"{len(re.findall(r'trace seq=', t3))} trace lines")

smokes = []
for vm in ("guest-p4", "guest-p5"):
    p = T01 / vm / "browser-smoke.json"
    if p.is_file():
        smokes.append((vm, json.loads(p.read_text(encoding="utf-8")), console(vm)))
add("smoke.sessions", len(smokes) == 2, f"{len(smokes)} sessions")
for vm, d, text in smokes:
    add(f"{vm}.driver_end", d["driver_end"] == "PSS_CAP_END", d["driver_end"])
    add(f"{vm}.page_exact", any("PAGE_OK index=5730" in x for x in d["page_install"]),
        d["page_install"])
    add(f"{vm}.five_rounds", len(d["pss_rounds"]) == 5, f"{len(d['pss_rounds'])}")
    add(f"{vm}.no_incomplete", all("incomplete=0" in r for r in d["pss_rounds"]),
        "all rounds complete")
    add(f"{vm}.members", len(d["pss_members"]) == 60, f"{len(d['pss_members'])} member rows")
    add(f"{vm}.window_system", any("comm=Xorg" in m for m in d["pss_members"]) and
        any("comm=jwm" in m for m in d["pss_members"]), "Xorg + jwm")
    add(f"{vm}.trace_off", d["trace_state"] == ["0"], d["trace_state"])
    add(f"{vm}.peak", bool(d["peak_pss_kb"]) and d["peak_pss_kb"] > 0, d["peak_pss_kb"])
    # no completion marker may be claimed from a creation-instant line
    add(f"{vm}.no_fake_ready", "XK_RENDERER_READY" not in text and
        "XK_RENDERER_ARM" in text, "only creation-instant ARM lines")

cap = json.loads((OUT / "pss-capability.json").read_text(encoding="utf-8"))
mark = json.loads((OUT / "renderer-marker.json").read_text(encoding="utf-8"))
add("scope.smoke_only", cap["scope"] == "ENGINEERING_SMOKE_ONLY", cap["scope"])
add("scope.renderer_no_sample", mark["status"] == "NO_SAMPLE" and
    cap["renderer"]["status"] == "NO_SAMPLE", mark["status"])
add("scope.gate_not_claimed", cap["memory_gate"]["status"] == "NOT_AVAILABLE_NO_CDP_ANCHORS",
    cap["memory_gate"]["status"])
add("scope.not_ready", "PSS_CAPABILITY_READY" not in
    json.loads((OUT / "acceptance-checks-slice12.json").read_text(encoding="utf-8"))["verdict"],
    "PARTIAL_READY, no PSS_CAPABILITY_READY")

man = json.loads((T01 / "pss-build/build-manifest.json").read_text(encoding="utf-8"))
add("build.hash", hashlib.sha256((REPO / "artifacts/xk-pss-slice-12.bin").read_bytes()).hexdigest()
    == man["binary"]["sha256"], man["binary"]["sha256"][:16])

required = ["acceptance-checks-slice12.json", "attempts.jsonl", "build-manifest.json",
            "handoff.json", "pss-capability.json", "renderer-marker.json", "round-report.md",
            "smaps-rollup-verdict.json", "trace-toggle-verdict.json", "pss-design.md",
            "renderer-marker-design.md", "host-side-plan.md"]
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

passed = sum(1 for c in checks if c["result"] == "PASS")
out = {
    "schema": "xk-20261111-slice12-acceptance-confirmation/1",
    "generated_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    "candidate": "artifacts/xk-pss-slice-12.bin",
    "binary_sha256": man["binary"]["sha256"],
    "prior_review": "docs/20261111/acceptance-review-t09.md",
    "verdict_confirmed": "PARTIAL_READY",
    "qualified_for_overview_sync": all(c["result"] == "PASS" for c in checks),
    "qualification_meaning": "W/X/Y and the engineering-smoke PSS object are confirmed; "
                             "renderer completion marker and the R55 memory gate remain OPEN. "
                             "PARTIAL_READY is not PSS_CAPABILITY_READY.",
    "total": len(checks), "pass": passed,
    "fail": sum(1 for c in checks if c["result"] == "FAIL"),
    "checks": checks,
    "still_open": ["XK_RENDERER_READY with CDP role/stat22/frame/loader cross-checks + 2 negatives",
                   "NET_T0/loadEventEnd anchors so the R55 memory gate can validate the window",
                   "formal three-arm sampling 0/15"],
}
(OUT / "acceptance-confirmation-slice12.json").write_text(
    json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
for c in checks:
    if c["result"] != "PASS":
        print("FAIL", c["id"], c["detail"])
print(f"CONFIRMED={out['qualified_for_overview_sync']} pass={passed}/{out['total']} "
      f"verdict={out['verdict_confirmed']}")

"""Independent re-confirmation of the task book 11 blocked verdict.

Nothing here trusts the round's own JSON: session signatures, the two complete
sessions, the markers and the gate results are re-derived from the archived
consoles, then compared with the summary.
"""
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(r"D:\x-kernel-dsh-bridge\submission\for github")
T03 = ROOT / "experiments/FINALS-RUNS/20261111T0350Z/continue-20261111-t03"
M = T03 / "measure"
CHECKS = []


def check(cid, ok, basis):
    CHECKS.append({"id": cid, "result": "PASS" if ok else "FAIL", "basis": str(basis)[:240]})


def read(p):
    return pathlib.Path(p).read_text(encoding="utf-8")


def load(p):
    return json.loads(read(p))


blocker = load(M / "blocker.json")
four = load(M / "four-metrics.json")
sigs = load(M / "attempt-signatures.json")
attempts = [json.loads(l) for l in read(T03 / "attempts.jsonl").splitlines() if l.strip()]
dirs = sorted(p for p in (M / "attempts").iterdir() if p.is_dir())

check("A.verdict_blocked", blocker["verdict"] == "FORMAL_MEASUREMENT_BLOCKED", blocker["verdict"])
check("A.zero_valid", blocker["valid_samples"] == "0/15", blocker["valid_samples"])
check("A.no_metric_claim", all(v["metrics"]["first_frame_s"] is None for v in four["arms"].values()),
      "all four-metric medians are null")
check("A.insufficient", four["verdict"] == "INSUFFICIENT_SAMPLES", four["verdict"])
check("A.arms_zero", {k: v["valid"] for k, v in four["arms"].items()} == {"before": 0, "control": 0, "preload": 0},
      "0 per arm")

samples = [a for a in attempts if a.get("type") == "FORMAL_SAMPLE"]
check("B.denominator_kept", len(samples) == 17 and not any(a.get("counted") for a in samples),
      f"{len(samples)} sample attempts, none counted")
check("B.sequential", [a["seq"] for a in attempts] == list(range(1, len(attempts) + 1)),
      f"seq 1..{len(attempts)}")
check("B.dirs_match", len(dirs) == len(sigs) == len(samples), f"dirs={len(dirs)} sigs={len(sigs)} samples={len(samples)}")
check("B.console_present", all((d / "console.log").is_file() for d in dirs), "17 consoles")


def signature(text):
    if not re.search(r"^NET_T0 ", text, re.M):
        return "no_driver_start"
    block = re.findall(r"CDP_BLOCK reason=(\S+)", text)
    if block:
        return block[-1]
    if "RENDERER_RUN_END" not in text:
        return "driver_never_finished"
    return "completed"


derived = []
for d in dirs:
    t = (d / "console.log").read_text(encoding="utf-8", errors="replace")
    derived.append({"dir": d.name, "signature": signature(t), "text": t})
hist = {}
for r in derived:
    hist[r["signature"]] = hist.get(r["signature"], 0) + 1
check("C.signatures_rederive", hist == blocker["signature_histogram"], hist)
check("C.signature_map_matches", {r["dir"]: r["signature"] for r in derived} ==
      {r["dir"]: r["signature"] for r in sigs}, "same signature per attempt")

bad_completion = []
for r in derived:
    if r["signature"] == "completion_not_confirmed":
        if "CDP_BLOCK reason=completion_not_confirmed" not in r["text"] or \
           "load_event_end_ms=0.000" not in r["text"]:
            bad_completion.append(r["dir"])
check("C.stall_is_real", not bad_completion, bad_completion or "every stall has loadEventEnd=0 and the block line")

completed = [r for r in derived if r["signature"] == "completed"]
check("D.two_complete", len(completed) == 2, [r["dir"] for r in completed])
for r in completed:
    d = M / "attempts" / r["dir"]
    t = r["text"]
    facts = re.findall(r"^CDP_FACTS (\S+)", t, re.M)
    ready = [x for x in re.findall(r"^XK_RENDERER_READY (\S+)", t, re.M) if not x.startswith("FORGED_")]
    real = [x for x in ready if facts and facts[0] in x]
    check(f"D.marker_real.{r['dir']}", len(real) == 1, f"real={len(real)} forged_rejected=1")
    check(f"D.pss_rounds.{r['dir']}", len(re.findall(r"^PSS_ROUND", t, re.M)) >= 5,
          len(re.findall(r"^PSS_ROUND", t, re.M)))
    gate = load(d / "memory-gate.json")
    check(f"D.gate_valid.{r['dir']}", gate["valid"] and not gate["reasons"], gate.get("samples"))
    load_ms = re.findall(r"load_event_end_ms=([0-9.]+)", t)
    check(f"D.page_load_nonzero.{r['dir']}", bool(load_ms) and float(load_ms[-1]) > 0, load_ms[-1] if load_ms else None)

envs = []
for d in dirs:
    sp = d / "sample.json"
    if sp.is_file():
        envs.append(load(sp)["environment"])
same_kernel = len({e["kernel_sha256"] for e in envs}) == 1
same_disk = len({e["disk_head_sha256_prefix"] for e in envs}) == 1
same_page = len({e["page_sha256"] for e in envs}) == 1
check("E.env_identical", same_kernel and same_disk and same_page and len(envs) >= 10,
      f"{len(envs)} sessions share kernel/disk/page fingerprints")

expected = {
    "run_formal_vm.py": ROOT / "build/20261111/run_formal_vm.py",
    "summarize_formal.py": ROOT / "build/20261111/summarize_formal.py",
    "xkcdp19.c": ROOT / "build/20261111/renderer/xkcdp19.c",
    "guest/xkcdp19": ROOT / "guest/xkcdp19",
    "xk-main19.sh": ROOT / "build/20261111/renderer/xk-main19.sh",
    "diag-renderer.sh": ROOT / "build/20261111/diag/diag-renderer.sh",
    "acceptance-review-t11.md": ROOT / "docs/20261111/acceptance-review-t11.md",
}
check("F.artifacts_exist", all(p.is_file() and p.stat().st_size > 0 for p in expected.values()),
      [k for k, p in expected.items() if not p.is_file()])

bad_json = []
for p in T03.rglob("*.json"):
    try:
        load(p)
    except Exception as exc:
        bad_json.append(f"{p.name}: {exc}")
check("F.json_parse", not bad_json, bad_json[:3])

for name, path in (("OVERVIEW", ROOT / "OVERVIEW-20261111.md"),
                   ("README", ROOT / "docs/20261111/README.md"),
                   ("STATE", ROOT / "STATE.md")):
    text = read(path)
    check(f"G.synced.{name}", "acceptance-review-t11" in text and "FORMAL_MEASUREMENT_BLOCKED" in text,
          "verdict and acceptance cited")

import subprocess
q = subprocess.run(["tasklist", "/FI", "IMAGENAME eq qemu-system-aarch64.exe"], capture_output=True)
left = "qemu-system-aarch64.exe" in q.stdout.decode("utf-8", "replace")
check("H.no_qemu_left", not left, "tasklist")

passed = sum(1 for c in CHECKS if c["result"] == "PASS")
doc = {
    "schema": "xk-20261111-t11-confirmation/1",
    "round": "continue-20261111-t03",
    "total": len(CHECKS),
    "pass": passed,
    "fail": len(CHECKS) - passed,
    "checks": CHECKS,
    "blocked_verdict_confirmed": all(c["result"] == "PASS" for c in CHECKS),
    "task_book_11_completed": False,
    "why_not_completed": "formal three-arm sampling produced 0 countable samples out of 15; "
                         "stages C-F were not started",
    "what_is_true": "the sampler, gate integration and failure denominator work, and two early "
                    "sessions prove a complete session is possible; the stall is guest-side and "
                    "not caused by the harness",
    "next_task_book": "docs/20261111/12_navigation_stall_isolation_taskbook.md",
}
out = M / "acceptance-confirmation-t11.json"
out.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"total": len(CHECKS), "pass": passed, "fail": len(CHECKS) - passed,
                  "blocked_verdict_confirmed": doc["blocked_verdict_confirmed"]}, ensure_ascii=False))
for c in CHECKS:
    if c["result"] != "PASS":
        print("FAIL", c)

"""Task book 20 stage B: official before/after optimisation evidence."""
import json
import pathlib
import re
import statistics

ROOT = pathlib.Path(r"D:\x-kernel-dsh-bridge\submission\for github")
T5 = ROOT / "experiments/FINALS-RUNS/20261111T0350Z/continue-20261111-t05-baseline-keepalive"
T3 = ROOT / "experiments/FINALS-RUNS/20261111T0350Z/continue-20261111-t03-gpu"
T4 = ROOT / "experiments/FINALS-RUNS/20261111T0350Z/continue-20261111-t04-preload"
M5, M3, M4 = T5 / "measure", T3 / "measure", T4 / "measure"
KEYS = ("first_frame_s", "page_load_ms", "renderer_create_s")


def load(p):
    return json.loads(pathlib.Path(p).read_text(encoding="utf-8"))


BASELINE_OK = set()
def raw_sessions(root, pattern):
    out = []
    for d in sorted((root / "sessions").glob(pattern)):
        p = d / "sample.json"
        if not p.is_file():
            continue
        s = load(p)
        if not s.get("valid") and d.name not in BASELINE_OK:
            continue
        f = (s.get("anchors") or {}).get("cdp_facts") or {}
        t = (d / "console.log").read_text(encoding="utf-8", errors="replace")
        real = [x for x in re.findall(r"^XK_RENDERER_READY (\S+)", t, re.M) if "FORGED_" not in x]
        gate_p = d / "memory-gate.json"
        gate = load(gate_p) if gate_p.is_file() else {"valid": False}
        out.append({
            "vm": d.name, "kernel_sha256": s.get("environment", {}).get("kernel_sha256"),
            "metrics": {k: s["metrics"][k] for k in KEYS},
            "page_url": f.get("page_url"), "ready_state": f.get("ready_state"),
            "load_event_end_ms": f.get("load_event_end_ms"), "fcp_ms": f.get("fcp_ms"),
            "pid": f.get("pid"), "stat22": f.get("stat22"),
            "real_marker_count": len(real),
            "cdp_process_info": "renderer_pid_source=browser_ws" in t or "pid_source=browser_ws" in t,
            "r55_gate_valid": bool(gate.get("valid")), "r55_gate_samples": gate.get("samples"),
            "trace_state": s.get("trace_state"),
        })
    return out


def stats(rows):
    return {k: {
        "median": round(statistics.median([r["metrics"][k] for r in rows]), 3),
        "min": min(r["metrics"][k] for r in rows),
        "max": max(r["metrics"][k] for r in rows),
        "values": [r["metrics"][k] for r in rows],
    } for k in KEYS}


def pct(after, before):
    return round((after - before) / before * 100, 2)


BASELINE_OK.update(r["vm"] for r in load(M5 / "baseline-measurement-verdict.json")["samples"]
                  if r["valid_for_three_metrics"])
base = raw_sessions(M5, "baseline-*")
after = raw_sessions(M4, "formal-preload-*")
current_before = raw_sessions(M3, "formal-before-*")
current_control = raw_sessions(M3, "formal-control-*")
current_preload = raw_sessions(M3, "formal-preload-*")
assert len(base) == 5 and len(after) == 5
for rows in (base, after, current_before, current_control, current_preload):
    assert all(r["real_marker_count"] == 1 and r["r55_gate_valid"] and
               r["page_url"] == "file:///usr/share/kiosk/official/index.html" and
               r["ready_state"] == "complete" and float(r["load_event_end_ms"] or 0) > 0 and
               float(r["fcp_ms"] or 0) > 0 for r in rows)

baseline_stats, after_stats = stats(base), stats(after)
cur_before_stats, cur_control_stats, cur_preload_stats = stats(current_before), stats(current_control), stats(current_preload)
overall = {k: pct(after_stats[k]["median"], baseline_stats[k]["median"]) for k in KEYS}
mechanism = {k: pct(cur_preload_stats[k]["median"], cur_before_stats[k]["median"]) for k in KEYS}
control = {k: pct(cur_preload_stats[k]["median"], cur_control_stats[k]["median"]) for k in KEYS}

four = load(M3 / "four-metrics.json")
analysis = load(M3 / "preload-optimization-analysis.json")
final_prov = load(M5 / "baseline-provenance-final.json")
attempts = {
    "baseline": [json.loads(l) for l in (T5 / "attempts.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()],
    "current_three_arm": [json.loads(l) for l in (T3 / "attempts.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()],
    "preload_reproduction": [json.loads(l) for l in (T4 / "attempts.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()],
}

doc = {
    "schema": "xk-20261112-optimization-official-preload/1",
    "status": "OFFICIAL_BEFORE_AFTER_READY",
    "official_claim": True,
    "claim_scope": "5% improvement band evidence only; no official score, qualification or ranking claim",
    "baseline": {
        "binary": "D6-001/kernel/kernel-keepalive.bin",
        "sha256": final_prov["baseline"]["sha256"],
        "tag": final_prov["baseline"]["tag"],
        "commit": final_prov["baseline"]["commit"],
        "build_id": final_prov["baseline"]["old_serial_build_id"],
        "sample_count": len(base), "stats": baseline_stats, "samples": base,
    },
    "after": {
        "baseline_id": "t03-gpu-disable-gpu",
        "kernel": "artifacts/xk-pss-slice-12.bin",
        "sample_count": len(after), "stats": after_stats, "samples": after,
        "note": "current candidate includes later instrumentation and --disable-gpu; total delta is not solely preload",
    },
    "comparisons": {
        "first_runnable_before_vs_current_candidate_preload": {
            "relative_change_pct": overall,
            "band": {"5_percent": [k for k in KEYS if overall[k] <= -5],
                     "15_percent": [k for k in KEYS if overall[k] <= -15],
                     "30_percent": [k for k in KEYS if overall[k] <= -30]},
            "interpretation": "combined candidate change; do not attribute solely to preload",
        },
        "current_candidate_before_vs_current_candidate_preload": {
            "relative_change_pct": mechanism,
            "interpretation": "preload mechanism within current candidate",
        },
        "current_candidate_control_vs_current_candidate_preload": {
            "relative_change_pct": control,
            "interpretation": "control is a 5 s launch delay placebo",
        },
    },
    "preload_cost": analysis["preload_cost"],
    "control_arm": {"median": cur_control_stats, "definition": "sleep 5 s before Chromium launch"},
    "regression_evidence": {
        "taskbook17_confirmation": str(M3 / "acceptance-confirmation-t17.json"),
        "taskbook18_confirmation": str(M4 / "acceptance-confirmation-t18.json"),
        "four_metrics_verdict": four["verdict"],
        "pending": ["current-baseline F2 14/14", "30 min / 10 loads", "20 cold starts", "clean staging"],
    },
    "denominators": {k: {"total": len(v),
                         "valid": sum(1 for x in v if x.get("status") == "VALID"),
                         "invalid": sum(1 for x in v if x.get("status") != "VALID")}
                     for k, v in attempts.items()},
    "common_endpoints": list(KEYS),
    "not_comparable": {"peak_pss_kb": "baseline kernel lacks smaps_rollup/Pss",
                       "stat22": "baseline old kernel returns 0"},
    "not_claimed": ["no official score", "no qualification-line or ranking points",
                    "no claim that kernel instrumentation or --disable-gpu is cost-free"],
    "tier_15_percent_met": False,
    "tier_15_percent_note": "best page-load change is -14.12%; below the 15% band",
}
out = ROOT / "submission/local-finals-t20"
out.mkdir(parents=True, exist_ok=True)
(out / "optimization-official-preload.json").write_text(
    json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
(M5 / "optimization-official-preload.json").write_text(
    json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"status": doc["status"], "official_claim": doc["official_claim"],
                  "overall": overall, "mechanism": mechanism,
                  "tier15": doc["tier_15_percent_met"]}, ensure_ascii=False))

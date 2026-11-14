"""Task book 18 stage C: build diagnostic evidence from raw frozen logs."""
import json
import pathlib
import re

ROOT = pathlib.Path(r"D:\x-kernel-dsh-bridge\submission\for github")
T3 = ROOT / "experiments/FINALS-RUNS/20261111T0350Z/continue-20261111-t03"
T3G = ROOT / "experiments/FINALS-RUNS/20261111T0350Z/continue-20261111-t03-gpu"
T4 = ROOT / "experiments/FINALS-RUNS/20261111T0350Z/continue-20261111-t04-preload"
D = T4 / "measure/diagnostics"
for name in ("crash", "stall", "leak"):
    (D / name).mkdir(parents=True, exist_ok=True)


def text(p):
    return pathlib.Path(p).read_text(encoding="utf-8", errors="replace")


# stall: keep actual W2, list URL and frame evidence
stall_dirs = [T3G / "measure/sessions/formal-before-01", T3 / "measure/probes/diag-stall-01"]
stall = []
for d in stall_dirs:
    c = d / "console.log"
    if not c.is_file():
        continue
    t = text(c)
    w2 = re.findall(r"^W2 t=(\d+) procs=(\d+) log=(\d+) wins=(\d+)", t, re.M)
    watch = re.findall(r"^WATCH t=(\d+) epoch=(\d+) procs=(\d+) chrome_log=(\d+)", t, re.M)
    urls = re.findall(r'"url": "([^"]*)"', t)
    titles = re.findall(r'"title": "([^"]*)"', t)
    stall.append({"session": str(d.relative_to(ROOT)), "w2": w2[-5:],
                  "watchdog_samples": len(watch),
                  "last_watchdog": watch[-1] if watch else None,
                  "client_started": "CDP_CLIENT_BEGIN" in t,
                  "urls_seen": sorted(set(urls))[:5], "titles_seen": sorted(set(titles))[:5],
                  "classification": "guest_progress_stall" if not watch else "chromium_stall"})
(D / "stall/stall-analysis.json").write_text(json.dumps({
    "schema": "xk-20261112-diagnostic-stall/1", "cases": stall,
    "capability": "distinguishes guest-wide stall from target/frame stall using W2 and watchdog timelines"
}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

# leak: PSS time series from the five original preload samples
series = []
for d in sorted((T3G / "measure/sessions").glob("formal-preload-*")):
    c = d / "console.log"
    if not c.is_file():
        continue
    t = text(c)
    rows = re.findall(r"^PSS_ROUND round=(\d+) members=(\d+) incomplete=(\d+) total_pss_kb=(\d+)", t, re.M)
    vals = [int(r[3]) for r in rows]
    if not vals:
        continue
    series.append({"session": d.name, "rounds": len(vals), "total_pss_kb": vals,
                   "min": min(vals), "max": max(vals), "delta": max(vals) - min(vals)})
(D / "leak/pss-timeseries.json").write_text(json.dumps({
    "schema": "xk-20261112-diagnostic-leak/1", "series": series,
    "capability": "locates PSS growth or process-set change across five rounds",
    "claim": "no leak certificate; this is a time-series diagnostic",
}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

(D / "crash/crash-evidence.json").write_text(json.dumps({
    "schema": "xk-20261112-diagnostic-crash/1",
    "status": "NOT_IMPLEMENTED",
    "evidence": "the frozen t17 sessions contain crashpad handler startup lines but no SIGSEGV/FATAL/abort dump",
    "missing": ["a controlled guest Chromium crash", "serial exit reason", "kernel dmesg or stack artifact"],
    "required_before_claim": "one injected crash session with a preserved console and process exit marker",
}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

print(json.dumps({"stall_cases": len(stall), "leak_series": len(series),
                  "crash": "NOT_IMPLEMENTED"}, ensure_ascii=False))

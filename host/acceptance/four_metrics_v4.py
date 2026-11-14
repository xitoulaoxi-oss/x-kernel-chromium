#!/usr/bin/env python3
"""Four finals metrics from v4 sessions (real RSS, creation event, page load).

One session per boot collects all four:
  * first frame   -- frame-watch.json (10 s screendump cadence, declared bracket);
  * page load     -- page-check.json navigationStart -> loadEventEnd, browser clock;
  * renderer creation -- marker process created at the launch dispatch and the
    renderer's own /proc/<pid>/stat field 22 (USER_HZ, same guest clock);
  * peak memory   -- guest rss-sampler.sh max of the per-instant sum over
    Chromium thread-group leaders (VmRSS from the page-table walk).

Usage: python host/acceptance/four_metrics_v4.py --session <dir> [...] --out <json>
Exit 0 only when every metric has >=5 valid samples in this set.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import statistics
import sys

ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
INDEX = "file:///usr/share/kiosk/official/index.html"
BUDGET_BYTES = 1_500_000_000


def load(path: pathlib.Path):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None


def stats(values):
    if not values:
        return None
    return {"n": len(values), "median": round(statistics.median(values), 3),
            "min": round(min(values), 3), "max": round(max(values), 3)}


def sample(session: pathlib.Path):
    row = {"session": session.name, "valid": {}, "reasons": []}
    text = ""
    console = session / "console.log"
    if console.is_file():
        text = ANSI.sub("", console.read_text(encoding="utf-8", errors="replace"))

    fw = load(session / "frame-watch.json") or {}
    analysis = fw.get("analysis") or {}
    row["first_frame_s"] = analysis.get("first_frame_s")
    row["first_frame_bracket_s"] = analysis.get("first_frame_bracket_s")
    row["valid"]["first_frame"] = bool(analysis.get("found"))

    page = load(session / "page-check.json") or {}
    startup = load(session / "startup-ready.json") or {}
    recovered = bool(startup.get("actions"))
    t0, t1 = page.get("time_origin"), page.get("page_load_end_ms")
    row["page_url"] = page.get("url")
    row["startup_actions"] = startup.get("actions") or []
    if page.get("ok") is True and isinstance(t0, (int, float)) and isinstance(t1, (int, float)) and t1 > t0:
        row["page_load_ms"] = round(t1 - t0, 1)
        # A reload/restart-then-ready document is a recovery, not a cold load.
        row["valid"]["page_load"] = (page.get("ready_state") == "complete"
                                     and page.get("url") == INDEX
                                     and not recovered)
        if recovered:
            row["reasons"].append("page load came after a startup recovery action")
    else:
        row["page_load_ms"] = None
        row["valid"]["page_load"] = False

    marker = re.search(r"(?m)^launch_marker_pid=(\d+) marker22=(\d+)\s*$", text)
    rend = re.search(r"(?m)^renderer_pid=(\d+)\s*$", text)
    r22 = re.search(r"(?m)^renderer_start22=(\d+)\s*$", text)
    if marker and rend and r22:
        m22, rr22 = int(marker.group(2)), int(r22.group(1))
        row["marker_pid"] = int(marker.group(1))
        row["renderer_pid"] = int(rend.group(1))
        row["creation_s"] = round((rr22 - m22) / 100.0, 2)
        row["valid"]["creation"] = 0 < (rr22 - m22) < 12000
    else:
        row["creation_s"] = None
        row["valid"]["creation"] = False

    rss = re.search(r"(?m)^RSDUMP n=(\d+) max_kb=(\d+)\s*$", text)
    if rss and int(rss.group(2)) > 0:
        row["rss_samples"] = int(rss.group(1))
        row["peak_rss_bytes"] = int(rss.group(2)) * 1024
        row["valid"]["memory"] = int(rss.group(1)) >= 10
    else:
        row["peak_rss_bytes"] = None
        row["valid"]["memory"] = False

    for key in ("first_frame", "page_load", "creation", "memory"):
        if not row["valid"].get(key):
            row["reasons"].append(f"{key} invalid")
    return row


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--session", action="append", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    rows = [sample(pathlib.Path(s)) for s in args.session]

    metrics = {}
    for key, field, unit in (("first_frame", "first_frame_s", "s"),
                             ("page_load", "page_load_ms", "ms"),
                             ("creation", "creation_s", "s"),
                             ("memory", "peak_rss_bytes", "bytes")):
        vals = [r[field] for r in rows if r["valid"].get(key) and r.get(field) is not None]
        # Five valid samples are the requirement; failed boots stay in n_total
        # and are reported as a failure rate, they do not erase valid samples.
        metrics[key] = {"unit": unit, "samples": vals, "summary": stats(vals),
                        "valid": len(vals) >= 5,
                        "n_valid": len(vals), "n_total": len(rows),
                        "failures": len(rows) - len(vals)}

    peaks = [r["peak_rss_bytes"] for r in rows if r["peak_rss_bytes"]]
    budget = {"object": "Chromium process-group sum of VmRSS at 1 s sample instants "
                        "(thread-group leaders only; shared frames counted once per address space)",
              "budget_bytes": BUDGET_BYTES, "budget_gib": round(BUDGET_BYTES / 2**30, 3),
              "peak_bytes": max(peaks) if peaks else None,
              "peak_gib": round(max(peaks) / 2**30, 3) if peaks else None,
              "verdict": ("PASS" if peaks and max(peaks) <= BUDGET_BYTES else
                          "FAIL" if peaks else "UNVERIFIED"),
              "caveat": "local protocol; the official contest object/script was not available"}
    doc = {"schema": "xk-four-metrics-v4/1", "candidate": "r6-rss",
           "rows": rows, "metrics": metrics, "resource_budget": budget,
           "note": "all four metrics come from the same boot protocol; a failed session stays in n_total"}
    pathlib.Path(args.out).write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n",
                                      encoding="utf-8")
    for key, m in metrics.items():
        s = m["summary"] or {}
        print(f"{key:12s} n={m['n_valid']}/{m['n_total']} median={s.get('median')} valid={m['valid']}")
    print("memory budget:", budget["verdict"], budget["peak_bytes"])
    return 0 if all(m["valid"] for m in metrics.values()) else 1


if __name__ == "__main__":
    sys.exit(main())

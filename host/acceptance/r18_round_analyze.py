#!/usr/bin/env python3
"""Round-18 session analyzer: validity gates and the four metrics.

Reads one session directory written by host/xkwin.ps1 (page mode) and reports:
  * admission gates (boot, page semantics, timing, memory coverage, identity, exit);
  * first frame (frame-watch bracket), page load (time_origin -> page_load_end_ms),
    renderer creation (marker starttime -> renderer starttime, same guest clock),
    whole-guest memory window (RAM - MemFree over the sampler rows);
  * Chromium RSS when the guest emitted an RSDUMP line.
It does not invent values: a missing input makes the corresponding gate false and
adds a reason.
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
RAM_KB = 4194304
MEM_BUDGET = 1500000000


def load(path: pathlib.Path):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None


def parse_mem(text: str):
    rows = []
    start = end = None
    report = None
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("MEMSTART"):
            m = re.search(r"([0-9]+\.[0-9]+)", s)
            if m:
                start = float(m.group(1))
            continue
        if s.startswith("MEMEND"):
            m = re.search(r"([0-9]+\.[0-9]+)", s)
            if m:
                end = float(m.group(1))
            continue
        if s.startswith("MEMREPORT"):
            report = s
            continue
        parts = s.split()
        if len(parts) == 12:
            try:
                stamp = float(parts[0].rstrip("N"))
                vals = [int(x) for x in parts[1:]]
            except ValueError:
                continue
            rows.append([stamp] + vals)
    return rows, start, end, report


def analyze(session: pathlib.Path, require_rss: bool = False):
    row = {"session": session.name, "path": str(session), "valid": {}, "reasons": []}
    run = load(session / "session-run.json") or load(session / "stability-run.json") or {}
    row["harness_exit"] = run.get("harness_exit")
    row["elapsed_s"] = run.get("elapsed_s")

    qm = load(session / "qemu-metrics.json") or {}
    row["qemu_peak_working_set_b"] = qm.get("peak_working_set_b")
    row["qemu_cpu_seconds"] = qm.get("cpu_seconds")
    row["qemu_wall_seconds"] = qm.get("wall_seconds")
    row["host_ram_b"] = qm.get("host_ram_b")

    page = load(session / "page-check.json") or {}
    fw = load(session / "frame-watch.json") or {}
    analysis = fw.get("analysis") or {}
    row["first_frame_s"] = analysis.get("first_frame_s")
    row["first_frame_bracket_s"] = analysis.get("first_frame_bracket_s")
    row["valid"]["first_frame"] = bool(analysis.get("found"))

    t0 = page.get("time_origin")
    t1 = page.get("page_load_end_ms")
    row["page_url"] = page.get("url")
    row["page_ok"] = page.get("ok")
    row["ready_state"] = page.get("ready_state")
    row["body_sha256"] = page.get("body_sha256")
    row["body_length"] = page.get("body_length")
    if page.get("ok") is True and isinstance(t0, (int, float)) and isinstance(t1, (int, float)) and t1 > t0:
        row["page_load_ms"] = round(t1 - t0, 1)
        row["valid"]["page_load"] = (page.get("ready_state") == "complete" and page.get("url") == INDEX)
    else:
        row["page_load_ms"] = None
        row["valid"]["page_load"] = False
    row["valid"]["page_semantics"] = bool(page.get("ok") is True and page.get("url") == INDEX
                                          and page.get("ready_state") == "complete")

    text = ""
    console = session / "console.log"
    if console.is_file():
        text = ANSI.sub("", console.read_text(encoding="utf-8", errors="replace"))

    marker = re.search(r"(?m)^launch_marker_pid=(\d+) marker22=(\d+)\s*$", text)
    rend = re.search(r"(?m)^renderer_pid=(\d+)\s*$", text)
    r22 = re.search(r"(?m)^renderer_start22=(\d+)\s*$", text)
    if marker and rend and r22:
        row["marker_pid"] = int(marker.group(1))
        row["renderer_pid"] = int(rend.group(1))
        row["creation_s"] = round((int(r22.group(1)) - int(marker.group(2))) / 100.0, 2)
        row["valid"]["creation"] = 0 < (int(r22.group(1)) - int(marker.group(2))) < 12000
    else:
        row["creation_s"] = None
        row["valid"]["creation"] = False

    rss = re.search(r"(?m)^RSDUMP n=(\d+) max_kb=(\d+)\s*$", text)
    if rss:
        row["rss_samples"] = int(rss.group(1))
        row["peak_rss_bytes"] = int(rss.group(2)) * 1024
        row["valid"]["rss"] = int(rss.group(1)) >= 10
    else:
        row["peak_rss_bytes"] = None
        row["valid"]["rss"] = False

    rows, mstart, mend, report = parse_mem(text)
    row["mem_report_line"] = report
    rep = None
    if report:
        m = re.search(r"MEMREPORT n=(\d+).*?first=([\d.]+) last=([\d.]+) max_gap=([\d.]+) peak_used_kb=(\d+) peak_used_bytes=(\d+) peak_t=([\d.]+)", report)
        if m:
            rep = {"n": int(m.group(1)), "first": float(m.group(2)), "last": float(m.group(3)),
                   "max_gap_s": float(m.group(4)), "peak_used_kb": int(m.group(5)),
                   "peak_used_bytes": int(m.group(6)), "peak_at_epoch": float(m.group(7))}
    row["mem_report"] = rep
    row["mem_start_epoch"] = mstart
    row["mem_end_epoch"] = mend
    if rows:
        used = [(r[0], (RAM_KB - r[2]) * 1024) for r in rows]
        stamps = [u[0] for u in used]
        gaps = [round(stamps[i] - stamps[i - 1], 3) for i in range(1, len(stamps))]
        peak_t, peak_b = max(used, key=lambda x: x[1])
        row["guest_memory"] = {
            "n": len(used),
            "first": stamps[0],
            "last": stamps[-1],
            "span_s": round(stamps[-1] - stamps[0], 3),
            "max_gap_s": max(gaps) if gaps else None,
            "median_gap_s": statistics.median(gaps) if gaps else None,
            "peak_used_bytes": peak_b,
            "peak_at_epoch": peak_t,
            "min_used_bytes": min(u[1] for u in used),
            "verdict": "PASS" if peak_b <= MEM_BUDGET else "FAIL",
        }
        gap = rep["max_gap_s"] if rep else (max(gaps) if gaps else 0)
        n = rep["n"] if rep else len(used)
        last_epoch = rep["last"] if rep else stamps[-1]
        page_end_s = (page.get("page_load_end_ms") or 0) / 1000.0
        row["valid"]["memory_coverage"] = bool(page.get("ok") is True and n >= 30 and gap <= 2.001
                                               and page_end_s > 0 and page_end_s <= last_epoch)
        if page.get("time_origin") and stamps[-1] * 1000.0 < page.get("time_origin"):
            row["valid"]["memory_coverage"] = False
            row["reasons"].append("memory window ends before page time_origin")
    else:
        row["guest_memory"] = None
        row["valid"]["memory_coverage"] = False

    row["valid"]["boot"] = bool(page.get("ok") is True and (row.get("harness_exit") in (0, None)))
    row["valid"]["exit_zero"] = (row.get("harness_exit") == 0)

    for key in ("first_frame", "page_load", "creation", "memory_coverage", "page_semantics", "exit_zero"):
        if not row["valid"].get(key):
            row["reasons"].append(key + " invalid")
    return row


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--session", action="append", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--arm", action="append", default=[])
    args = ap.parse_args()
    sessions = [pathlib.Path(s) for s in args.session]
    arms = dict(a.split("=", 1) for a in args.arm) if args.arm else {}
    rows = []
    for s in sessions:
        r = analyze(s)
        r["arm"] = arms.get(s.name)
        rows.append(r)

    def vals(field):
        return [r[field] for r in rows if r.get(field) is not None and r["valid"].get("page_load" if field == "page_load_ms" else "x", True)]

    doc = {
        "schema": "xk-r18-sample-validity/1",
        "sessions": rows,
        "gates": {
            "boot_and_exit": sum(1 for r in rows if r["valid"].get("boot") and r["valid"].get("exit_zero")),
            "page_semantics": sum(1 for r in rows if r["valid"].get("page_semantics")),
            "first_frame": sum(1 for r in rows if r["valid"].get("first_frame")),
            "page_load": sum(1 for r in rows if r["valid"].get("page_load")),
            "creation": sum(1 for r in rows if r["valid"].get("creation")),
            "memory_coverage": sum(1 for r in rows if r["valid"].get("memory_coverage")),
            "n_total": len(rows),
        },
        "note": "a failed gate stays in the denominator; no value is inferred",
    }
    pathlib.Path(args.out).write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for r in rows:
        gm = r.get("guest_memory") or {}
        print(f"{r['session']:14s} exit={r['harness_exit']} page_load_ms={r.get('page_load_ms')} "
              f"first={r.get('first_frame_s')} creation={r.get('creation_s')} "
              f"mem_peak={gm.get('peak_used_bytes')} mem_n={gm.get('n')} gates={r['valid']}")
    print("gates:", doc["gates"])
    return 0


if __name__ == "__main__":
    sys.exit(main())

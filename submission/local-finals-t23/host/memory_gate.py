#!/usr/bin/env python3
"""Shared memory-window gate for the formal supervisor/summarizer.

Reads one frozen raw guest-mem sample file and recomputes RAM-MemFree.
R55 hardening: finite anchors, ordered window, strict row/report parsing and
structured rejection reasons.  The gate rejects a MEMREPORT that conflicts
with the raw samples it is supposed to summarise.
"""
import argparse
import json
import math
import pathlib
import re

RAM_KB = 4194304
BUDGET = 1_500_000_000
REPORT_RE = re.compile(
    r"MEMREPORT\s+n=(\d+).*?peak_used_kb=(\d+)\s+peak_used_bytes=(\d+)"
)


def _num(text):
    try:
        value = float(text)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(value):
        return None
    return value


def parse(path):
    text = pathlib.Path(path).read_text(encoding="utf-8", errors="replace")
    start = end = None
    report = None
    rows = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        parts = line.split()
        head = parts[0]
        if head == "MEMSTART":
            if start is not None:
                return None, "duplicate MEMSTART"
            if len(parts) != 2 or not parts[1].startswith("epoch="):
                return None, "bad MEMSTART"
            start = _num(parts[1].split("=", 1)[1])
            if start is None:
                return None, "non-finite MEMSTART"
        elif head == "MEMEND":
            if end is not None:
                return None, "duplicate MEMEND"
            if len(parts) != 2 or not parts[1].startswith("epoch="):
                return None, "bad MEMEND"
            end = _num(parts[1].split("=", 1)[1])
            if end is None:
                return None, "non-finite MEMEND"
        elif head == "MEMREPORT":
            match = REPORT_RE.search(line)
            if not match:
                return None, "malformed MEMREPORT"
            report = {
                "n": int(match.group(1)),
                "peak_used_kb": int(match.group(2)),
                "peak_used_bytes": int(match.group(3)),
            }
        elif len(parts) == 12:
            values = [_num(x) for x in parts]
            if any(v is None for v in values):
                return None, "non-finite or bad numeric row: " + line[:60]
            rows.append(values)
        else:
            return None, "bad row: " + line[:60]
    return {"start": start, "end": end, "rows": rows, "report": report}, None


def validate(path, net_t0=None, load_end=None, require_anchors=False):
    reasons = []
    missing_anchor = net_t0 is None or load_end is None
    if require_anchors and missing_anchor:
        reasons.append("NET_T0/loadEnd anchors missing")
    if net_t0 is not None:
        if not math.isfinite(net_t0) or net_t0 <= 0:
            reasons.append("NET_T0 not finite/positive")
    if load_end is not None:
        if not math.isfinite(load_end) or load_end <= 0:
            reasons.append("loadEnd not finite/positive")
    if net_t0 is not None and load_end is not None:
        if math.isfinite(net_t0) and math.isfinite(load_end) and load_end <= net_t0:
            reasons.append("loadEnd <= NET_T0")
    p = pathlib.Path(path)
    if not p.is_file() or p.stat().st_size == 0:
        return {"valid": False, "reasons": ["missing or empty snapshot"]}
    doc, err = parse(p)
    if err:
        return {"valid": False, "reasons": [err], "bytes": p.stat().st_size}
    rows = doc["rows"]
    if not rows:
        return {"valid": False, "reasons": ["no raw samples"], "bytes": p.stat().st_size}
    ts = [r[0] for r in rows]
    if any(not math.isfinite(x) for r in rows for x in r):
        reasons.append("non-finite value")
    if doc["start"] is None or doc["end"] is None:
        reasons.append("missing MEMSTART/MEMEND")
    if any(b < a for a, b in zip(ts, ts[1:])):
        reasons.append("time reversed")
    gaps = [b - a for a, b in zip(ts, ts[1:])]
    max_gap = max(gaps) if gaps else 0.0
    if max_gap > 2.0:
        reasons.append("sample gap over 2 s")
    if doc["start"] is not None and ts[0] < doc["start"]:
        reasons.append("first sample before MEMSTART")
    if net_t0 is not None and doc["start"] is not None and doc["start"] > net_t0:
        reasons.append("MEMSTART after NET_T0")
    if net_t0 is not None and ts[0] > net_t0:
        reasons.append("first sample after NET_T0")
    if load_end is not None and ts[-1] < load_end + 20:
        reasons.append("coverage short of loadEnd+20")
    for r in rows:
        if not (0.0 <= r[2] <= RAM_KB):
            reasons.append("MemFree outside 0..RAM")
            break
    if doc["end"] is not None and ts and doc["end"] < ts[-1]:
        reasons.append("MEMEND before last sample")
    peak_used = max(RAM_KB - r[2] for r in rows) * 1024
    if peak_used > BUDGET:
        reasons.append("peak used over 1.5e9 B")
    report = doc["report"]
    if report is not None:
        if report["n"] != len(rows):
            reasons.append("MEMREPORT sample count conflicts with raw rows")
        tolerance = max(1024.0, peak_used * 0.01)
        if abs(float(report["peak_used_bytes"]) - peak_used) > tolerance:
            reasons.append("MEMREPORT peak conflicts with raw samples")
    return {
        "valid": not reasons,
        "reasons": reasons,
        "samples": len(rows),
        "first": ts[0],
        "last": ts[-1],
        "max_gap_s": max_gap,
        "peak_used_bytes": peak_used,
        "start": doc["start"],
        "end": doc["end"],
        "memreport": report,
        "bytes": p.stat().st_size,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--net-t0", type=float, default=None)
    ap.add_argument("--load-end", type=float, default=None)
    ap.add_argument("--out", required=True)
    ap.add_argument("--require-anchors", action="store_true")
    a = ap.parse_args()
    res = validate(a.file, a.net_t0, a.load_end, a.require_anchors)
    pathlib.Path(a.out).write_text(json.dumps(res, indent=2) + chr(10), encoding="utf-8")
    print(json.dumps({"valid": res["valid"], "reasons": res["reasons"]}))


if __name__ == "__main__":
    main()

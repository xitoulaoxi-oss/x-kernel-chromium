"""Summarise task book 11 formal samples into four metrics per arm.

Reads only archived artefacts, re-runs the R55 memory gate on each frozen
guest-mem.log, and refuses to count a session that does not satisfy every
contract condition.  Failed sessions stay in the denominator.
"""
import argparse
import json
import pathlib
import re
import statistics
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "build/r51"))
import memory_gate  # noqa: E402

METRICS = {
    "first_frame_s": "first frame of the official page (screendump pixel proof)",
    "page_load_ms": "navigationStart -> loadEventEnd on the official page (ms)",
    "renderer_create_s": "NET_T0 -> renderer completion marker (s)",
    "peak_pss_kb": "peak summed PSS, Chromium tree + window system (kB)",
}


def kv(line):
    return dict(tok.split("=", 1) for tok in line.split() if "=" in tok)


def check_session(s):
    """Return (counted, reasons, detail) for one session directory."""
    sp = s / "sample.json"
    if not sp.is_file():
        return False, ["no sample.json"], {}
    d = json.loads(sp.read_text(encoding="utf-8"))
    text = (s / "console.log").read_text(encoding="utf-8", errors="replace")
    reasons = list(d.get("invalid_reasons") or [])
    m = d["metrics"]

    facts = d["anchors"].get("cdp_facts") or {}
    t0 = d["anchors"].get("net_t0") or []
    load_end = None
    if facts:
        load_end = (float(facts["time_origin_ms"]) + float(facts["load_event_end_ms"])) / 1000.0

    gate = {"valid": False, "reasons": ["not run"]}
    gm = s / "guest-mem.log"
    if gm.is_file() and t0 and load_end:
        gate = memory_gate.validate(gm, float(t0[0][0]), load_end, require_anchors=True)
        (s / "memory-gate.json").write_text(
            json.dumps(gate, indent=2) + "\n", encoding="utf-8")
    if not gate.get("valid"):
        reasons.append("memory gate: " + "; ".join(gate.get("reasons") or []))

    rounds = [kv(x) for x in re.findall(r"^PSS_ROUND[^\r\n]*", text, re.M)]
    if len(rounds) < 5:
        reasons.append("fewer than 5 PSS rounds")
    if any(r.get("incomplete") != "0" for r in rounds):
        reasons.append("incomplete PSS round")
    member_ok = False
    pid, st = facts.get("pid"), facts.get("stat22")
    if pid and st:
        member_ok = any(("pid=" + pid) in ln and ("starttime=" + st) in ln
                        for ln in re.findall(r"^PSS_MEMBER[^\r\n]*", text, re.M))
        if not member_ok:
            reasons.append("renderer pid/starttime not in PSS member list")
    if not (re.search(r"^PSS_MEMBER[^\r\n]*comm=Xorg\b", text, re.M) and
            re.search(r"^PSS_MEMBER[^\r\n]*comm=jwm\b", text, re.M)):
        reasons.append("no window-system member in PSS rounds")

    for key in ("first_frame_s", "page_load_ms", "renderer_create_s", "peak_pss_kb"):
        if not m.get(key):
            reasons.append("missing metric " + key)

    return (not reasons), reasons, {
        "vm": d["vm"], "arm": d["arm"], "nonce": d["nonce"],
        "metrics": m, "gate_samples": gate.get("samples"),
        "gate_valid": bool(gate.get("valid")),
        "pss_rounds": len(rounds), "member_ok": member_ok,
        "trace": d.get("trace_state"), "qemu_stop": d.get("qemu_stop"),
        "environment": d.get("environment"),
    }


def stats(values):
    if not values:
        return None
    return {
        "n": len(values),
        "median": round(statistics.median(values), 3),
        "min": round(min(values), 3),
        "max": round(max(values), 3),
        "range": round(max(values) - min(values), 3),
        "rel_range_pct": round((max(values) - min(values)) / statistics.median(values) * 100, 2),
        "values": [round(v, 3) for v in values],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("t03")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    t03 = pathlib.Path(a.t03)
    sessions = sorted(p for p in (t03 / "measure/sessions").iterdir() if p.is_dir())
    rows, rejected = [], []
    for s in sessions:
        counted, reasons, detail = check_session(s)
        detail["counted"] = counted
        detail["reasons"] = reasons
        (rows if counted else rejected).append(detail)

    arms = {}
    for arm in ("before", "control", "preload"):
        sel = [r for r in rows if r["arm"] == arm]
        arms[arm] = {
            "valid": len(sel),
            "required": 5,
            "status": "OK" if len(sel) >= 5 else "INSUFFICIENT_SAMPLES",
            "metrics": {k: stats([float(r["metrics"][k]) for r in sel]) for k in METRICS},
        }

    attempts_files = sorted((t03 / "measure/attempts").glob("*/sample.json")) \
        if (t03 / "measure/attempts").is_dir() else []
    doc = {
        "schema": "xk-20261111-formal-four-metrics/1",
        "t03": str(t03),
        "metric_definitions": METRICS,
        "arms": arms,
        "attempts": {
            "sessions_on_disk": len(sessions),
            "counted": len(rows),
            "rejected": len(rejected),
            "rejected_detail": [{k: r.get(k) for k in ("vm", "arm", "reasons")} for r in rejected],
            "superseded_attempts": len(attempts_files),
        },
        "verdict": ("FORMAL_MEASUREMENT_COMPLETE"
                    if all(v["status"] == "OK" for v in arms.values())
                    else "INSUFFICIENT_SAMPLES"),
        "environment": rows[0]["environment"] if rows else None,
    }
    out = pathlib.Path(a.out) if a.out else t03 / "measure/four-metrics.json"
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"verdict": doc["verdict"],
                      "counted": len(rows), "rejected": len(rejected),
                      "arms": {k: v["valid"] for k, v in arms.items()}}, ensure_ascii=False))


if __name__ == "__main__":
    main()

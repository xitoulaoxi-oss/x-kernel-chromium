#!/usr/bin/env python3
"""Taskbook 24 P0: parse guest T24_* markers and QMP two-stage evidence.

Read-only. Never writes acceptance verdicts, never fabricates PSS.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from host.qmp_memory_export import Qmp  # noqa: E402


def parse_kv(line: str) -> dict:
    # Keys must start at the beginning of the string or after whitespace, so a
    # fragment like "crashpad-handler-pid=0" can never become key "pid".
    out = {}
    for m in re.finditer(r"(?:^|\s)(\w+)=([^\s]*)", line):
        out[m.group(1)] = m.group(2)
    return out


def parse_guest(console_path: pathlib.Path) -> dict:
    text = console_path.read_text(encoding="utf-8", errors="replace") if console_path.is_file() else ""
    clean = re.sub(r"\x1b\[[0-9;]*m", "", text)
    lines = clean.splitlines()
    in_block = False
    procs, ps_lines, totals = [], [], {}
    begin_ts = None
    for l in lines:
        if "T24_OBS_BEGIN" in l:
            in_block = True
            m = re.search(r"ts=(\d+)", l)
            begin_ts = int(m.group(1)) if m else None
            continue
        if "T24_OBS_END" in l:
            in_block = False
            continue
        if not in_block:
            continue
        if "T24_PS_BEGIN" in l or "T24_PS_END" in l:
            continue
        if "T24_PROC " in l:
            body = l.split("T24_PROC ", 1)[1]
            # cmd= is a free-text tail that may itself contain "...-pid=0";
            # parsing it as key/value would overwrite the real pid.
            head, sep, cmd_tail = body.partition(" cmd=")
            p = parse_kv(head)
            if sep:
                p["cmd"] = cmd_tail.strip()
            pss = p.get("pss_kb", "NA")
            p["pss_kb"] = int(pss) if str(pss).isdigit() else None
            procs.append(p)
        elif "T24_PSS_TOTAL" in l:
            totals = parse_kv(l.split("T24_PSS_TOTAL ", 1)[1])
        else:
            ps_lines.append(l)
    roles = {}
    for p in procs:
        roles.setdefault(p.get("role", "unknown"), []).append(p["pid"])
    return {
        "schema": "xk-t24-startup-observe/1",
        "source": str(console_path),
        "marker_present": "T24_OBS_BEGIN" in clean and "T24_OBS_END" in clean,
        "observed_ts": begin_ts,
        "process_count": len(procs),
        "pss_readable_count": sum(1 for p in procs if p["pss_kb"] is not None),
        "roles": {k: v for k, v in roles.items()},
        "renderer_pids": roles.get("renderer", []),
        "browser_pids": roles.get("browser", []),
        "pss_total": {k: (int(v) if str(v).isdigit() else v) for k, v in totals.items()},
        "processes": procs,
        "ps_snapshot_lines": ps_lines[:80],
        "capability": {
            "smaps_rollup_readable": any(p["pss_kb"] is not None for p in procs),
            "role_source": "/proc/<pid>/cmdline (proc evidence, NOT CDP SystemInfo)",
            "guest_pss_vs_host_qemu_ws": "Pss: from guest smaps_rollup; host QEMU peak working set is NOT guest PSS",
        },
        "not_claimed": ["leak detection", "renderer role confirmed by CDP", "PSS comparable across toolchains"],
    }


def qmp_snapshot(port: int, stage: str, do_stop: bool = False) -> dict:
    """Capture one QMP stage. stage is explicit: before_stop | after_stop."""
    q = Qmp(port)
    out = {"capture_stage": stage, "qmp_port": port}
    try:
        out["query_status"] = q.cmd({"execute": "query-status"})
        try:
            out["cpus"] = q.cmd({"execute": "query-cpus-fast"})
        except Exception as exc:
            out["cpus_error"] = str(exc)
        regs = q.hmp("info registers -a")
        out["registers_raw"] = regs
        out["pcs"] = re.findall(r"PC=([0-9a-f]+)", regs or "")
        out["els"] = re.findall(r"PSTATE=[0-9a-f]+ \S+ (EL\w+)", regs or "")
        if do_stop:
            try:
                out["stop_reply"] = q.cmd({"execute": "stop"})
                out["status_after_stop"] = q.cmd({"execute": "query-status"})
            except Exception as exc:
                out["stop_error"] = str(exc)
    except Exception as exc:
        out["error"] = str(exc)
    finally:
        q.close()
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", required=True, choices=["parse-guest", "qmp-stage"])
    ap.add_argument("--console", default="")
    ap.add_argument("--port", type=int, default=0)
    ap.add_argument("--stage", default="before_stop", choices=["before_stop", "after_stop"])
    ap.add_argument("--stop", action="store_true", help="issue QMP stop after capturing")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    if args.mode == "parse-guest":
        doc = parse_guest(pathlib.Path(args.console))
        if not doc["marker_present"]:
            doc["warning"] = "T24 markers missing: diagnostic script not executed or console truncated"
    else:
        if not args.port:
            ap.error("--port required for qmp-stage")
        doc = qmp_snapshot(args.port, args.stage, args.stop)
    pathlib.Path(args.out).write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in doc.items() if k not in ("registers_raw", "processes", "ps_snapshot_lines", "cpus")},
                     ensure_ascii=False)[:1200])


if __name__ == "__main__":
    main()

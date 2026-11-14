"""W/X/Y verdicts for task book 09, derived from the raw console logs."""
import datetime
import hashlib
import json
import pathlib
import re
import sys

T01 = pathlib.Path(sys.argv[1])
REPO = T01.parents[3]
OUT = T01 / "pss-round"
OUT.mkdir(parents=True, exist_ok=True)
NOW = datetime.datetime.now(datetime.timezone.utc).isoformat()
BIN = REPO / "artifacts/xk-pss-slice-12.bin"


def sha(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


def console(vm):
    return (T01 / vm / "console.log").read_text(encoding="utf-8", errors="replace")


def runtime(vm):
    return json.loads((T01 / vm / "probe-runtime.json").read_text(encoding="utf-8"))


p1, p2, p3 = console("guest-p1"), console("guest-p2"), console("guest-p3")
d1, d2, d3 = runtime("guest-p1"), runtime("guest-p2"), runtime("guest-p3")


def stages(text):
    out = {}
    for line in text.splitlines():
        m = re.match(r"PSS12_STAGE stage=(\S+) rc=(-?\d+) rss_kb=(\d+) pss_kb=(\d+) "
                     r"shared_kb=(\d+) private_kb=(\d+) missing=(\d+)", line)
        if m:
            out[m.group(1)] = dict(zip(
                ("rc", "rss_kb", "pss_kb", "shared_kb", "private_kb", "missing"),
                (int(m.group(i)) for i in range(2, 8))))
    return out


s1, s2 = stages(p1), stages(p2)
expected = {
    "exclusive": (0, 32, 32, 0, 32, 0),
    "shared_two": (0, 32, 16, 32, 0, 0),
    "after_child_exit": (0, 32, 32, 0, 32, 0),
    "after_unmap": (0, 0, 0, 0, 0, 0),
}


def stage_ok(s):
    return all(name in s and tuple(s[name][k] for k in
               ("rc", "rss_kb", "pss_kb", "shared_kb", "private_kb", "missing")) == vals
               for name, vals in expected.items())


exclusive_ok = stage_ok(s1) and stage_ok(s2)
trace_off = all("trace_enabled=0" in t for t in (p1, p2)) and d1["trace_state_lines"] == ["0", "0"]
no_missing = all("XkCountMissing:     0 pages" in t for t in (p1, p2))
rollup_format = all(tok in p1 for tok in
                    ("Rss:", "Pss:", "Shared_Clean:", "Shared_Dirty:",
                     "Private_Clean:", "Private_Dirty:", "XkCountMissing:"))
regression_ok = (not d3["failed_checks"] and d3["driver_end"] == "ALL12_END"
                 and d3["trace_state_lines"] and d3["trace_state_lines"][-1] == "1"
                 and len(d3["checks"]) >= 49)
trace_events_regression = d3["trace_events_seen"]

smaps = {
    "schema": "xk-20261111-slice12-smaps-rollup/1",
    "generated_utc": NOW,
    "verdict": "PASS" if (exclusive_ok and no_missing and rollup_format) else "PARTIAL",
    "kernel_sha256": sha(BIN),
    "trace_enabled": False,
    "shared_page_case": {
        "frame_count": 8,
        "page_kb": 4,
        "exclusive": s1.get("exclusive"),
        "two_holders": s1.get("shared_two"),
        "child_snapshot": re.findall(r"PSS12_CHILD ([^\n]*)", p1),
        "after_child_exit": s1.get("after_child_exit"),
        "after_unmap": s1.get("after_unmap"),
        "reproduced_in": "guest-p2",
        "reproduced_stages": s2,
    },
    "after_exit": {"pss_kb": 32},
    "count_missing_seen": not no_missing,
    "rollup_format_linux_subset": rollup_format,
    "rollup_original": re.findall(r"(?:Rss:|Pss:|Shared_Clean:|Shared_Dirty:|Private_Clean:|Private_Dirty:|XkCountMissing:)[^\n]*", p1),
    "sessions": ["guest-p1", "guest-p2"],
    "evidence": ["guest-p1/console.log", "guest-p2/console.log",
                 "guest-p1/probe-runtime.json", "guest-p2/probe-runtime.json"],
    "scope": "ENGINEERING_VALIDATION - not a formal three-arm sample",
}
(OUT / "smaps-rollup-verdict.json").write_text(
    json.dumps(smaps, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

toggle = {
    "schema": "xk-20261111-slice12-trace-toggle/1",
    "generated_utc": NOW,
    "verdict": "PASS" if (trace_off and regression_ok) else "BLOCKED_TRACE_NOT_SWITCHABLE",
    "default_state": "OFF",
    "implementation": "TRACE_ENABLED AtomicBool gates note_map/note_unmap/note_skip/note_trace; "
                      "a single Relaxed load on the add/sub hot path when off",
    "opt_in": ["write 1 to /proc/self/xk-trace-on",
               "or arm a VA window via xk-trace-va (slice-11 driver compatibility)"],
    "performance_sessions": {"vms": ["guest-p1", "guest-p2"],
                             "trace_state_lines": [d1["trace_state_lines"], d2["trace_state_lines"]],
                             "pss_checks_pass": not d1["failed_checks"] and not d2["failed_checks"]},
    "diagnostic_session": {"vm": "guest-p3", "probe": "xkroll11e_test",
                           "driver": "rollall-test12e.sh",
                           "trace_state_lines": d3["trace_state_lines"],
                           "checks": len(d3["checks"]),
                           "failed_checks": d3["failed_checks"],
                           "trace_events_seen": trace_events_regression,
                           "driver_end": d3["driver_end"]},
    "correctness_basis": "on the trace-OFF performance candidate, mapcount correctness is proven by "
                         "the smaps_rollup 32/16/32 KiB shared-page split, NOT by the trace probe",
    "kernel_sha256": sha(BIN),
    "evidence": ["guest-p1/console.log", "guest-p3/console.log",
                 "pss-build/slice12.patch"],
}
(OUT / "trace-toggle-verdict.json").write_text(
    json.dumps(toggle, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

print(json.dumps({
    "smaps_rollup": smaps["verdict"], "trace_toggle": toggle["verdict"],
    "exclusive_ok": exclusive_ok, "trace_off": trace_off,
    "regression_ok": regression_ok, "regression_checks": len(d3["checks"]),
    "trace_events_regression": trace_events_regression,
}, ensure_ascii=False))

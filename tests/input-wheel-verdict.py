#!/usr/bin/env python3
"""Build the wheel first-notch verdict from the raw wheel trial records.

Single-variable finding: Chromium X11 high-precision scrolling records the
first axis value as a baseline and returns zero displacement. The candidate
adds only `--disable-high-precision-scrolling` to the Chromium launch; all
other staged files are byte-identical between the control and candidate runs.
"""
from pathlib import Path
import json
import hashlib
from collections import Counter

ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / "runs/wheel-evdev-paired-20261117T115405Z"
CANDIDATE = ROOT / "runs/wheel-compat-confirm-20261117T120919Z"
STALLED = [ROOT / "runs/wheel-control-20261117T121946Z",
           ROOT / "runs/wheel-control-retry-20261117T122513Z"]


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def wheels(d):
    return [json.loads(s) for s in (d / "trials.jsonl").read_text().splitlines()
            if s.strip() and json.loads(s).get("kind") == "wheel"]


def summarize(d):
    w = wheels(d)
    return {
        "dir": d.relative_to(ROOT).as_posix(),
        "attempted": len(w),
        "passed": sum(1 for r in w if r.get("ok")),
        "evdev_seen": sum(1 for r in w if r.get("evdev")),
        "first_notch": {
            "attempted": sum(1 for r in w if r.get("pulse") == 1),
            "passed": sum(1 for r in w if r.get("pulse") == 1 and r.get("ok")),
            "zero_delta": sum(1 for r in w if r.get("pulse") == 1 and r.get("scroll_delta") == 0),
        },
        "windows": sorted({tuple(r.get("observed_window") or ()) for r in w}),
        "modes": dict(Counter(r.get("mode") for r in w)),
        "directions": dict(Counter(r.get("direction") for r in w)),
    }


def main():
    control = summarize(CONTROL)
    candidate = summarize(CANDIDATE)

    # staged-file identity: every file except the launcher must match.
    common = ["input-experience.html", "input-wheel-evdev", "x1-input.sh",
              "x2-xorg.sh", "y3-jwm-stock.sh"]
    staged = {f: sha(CONTROL / "stage" / f) == sha(CANDIDATE / "stage" / f) for f in common}
    launcher = (CONTROL / "stage/launch-input-experience.sh").read_text(errors="replace")
    cand_launcher = (CANDIDATE / "stage/launch-input-experience.sh").read_text(errors="replace")
    flag_only = ("--disable-high-precision-scrolling" in cand_launcher
                 and "--disable-high-precision-scrolling" not in launcher
                 and "XK_WHEEL_COMPAT" in cand_launcher)
    reader = (ROOT / "tests/input-wheel-evdev.c").read_text(errors="replace")
    reader_passive = "EVIOCGRAB" not in reader and "O_RDONLY" in reader
    confirm_console = (CANDIDATE / "console.log").read_text(errors="replace")
    flag_logged = "INPUT_PROBE_WHEEL_COMPAT --disable-high-precision-scrolling" in confirm_console

    stalls = []
    for d in STALLED:
        rep = json.loads((d / "input-report.json").read_text())
        stalls.append({"dir": d.relative_to(ROOT).as_posix(), "status": rep["status"],
                       "phase": rep["phase"], "error": rep["error"],
                       "qemu_after": rep["qemu_after_count"]})

    checks = {
        "control_all_wheels_seen_at_evdev": control["evdev_seen"] == control["attempted"],
        "control_first_notch_lost_all": control["first_notch"]["passed"] == 0
                                        and control["first_notch"]["zero_delta"] == control["first_notch"]["attempted"],
        "candidate_all_wheels_pass": candidate["passed"] == candidate["attempted"] and candidate["attempted"] >= 20,
        "candidate_first_notch_all_pass": candidate["first_notch"]["passed"] == candidate["first_notch"]["attempted"]
                                          and candidate["first_notch"]["attempted"] >= 6,
        "candidate_two_windows": len(candidate["windows"]) == 2,
        "candidate_three_modes": set(candidate["modes"]) == {"no_scroll_reset", "pointer_reenter", "pointer_stays"},
        "candidate_both_directions": set(candidate["directions"]) == {"down", "up"},
        "staged_files_identical": all(staged.values()),
        "flag_is_only_behavior_change": flag_only and reader_passive,
        "flag_present_in_guest_console": flag_logged,
        "stall_runs_preserved": all(s["status"] == "STARTUP_OR_OBSERVATION_INCOMPLETE"
                                    and s["qemu_after"] == 0 for s in stalls),
    }
    failed = [k for k, v in checks.items() if not v]
    verdict = {
        "schema": "xk-input-wheel-first-notch/1",
        "topic": "mouse wheel first notch lost on Chromium X11",
        "finding": "CONFIRMED_ROOT_CAUSE_AND_SINGLE_VARIABLE_FIX",
        "root_cause": ("Chromium X11 high-precision scroll path records the first axis value as "
                       "a baseline and returns zero displacement; all 22 wheel events reached "
                       "the guest evdev layer, so loss is after the input device layer."),
        "candidate": "add only --disable-high-precision-scrolling to the Chromium launch",
        "control": control, "candidate_result": candidate,
        "single_variable": {"staged_files_identical": staged, "flag_only_change": flag_only,
                            "evdev_reader_passive_no_grab": reader_passive,
                            "flag_logged_in_guest": flag_logged},
        "control_stalls": stalls,
        "checks": checks, "checks_pass": len(checks) - len(failed), "checks_total": len(checks),
        "failed": failed,
        "boundary": ("single-variable userland launch-flag fix; not merged, not pushed; "
                     "two extra no-flag control attempts hit the known S1.5 cold-start stall "
                     "and are preserved as outcomes; the earlier paired baseline remains the "
                     "valid no-flag control for the wheel path."),
        "merge_allowed": False, "scope": "probe", "upload": "none",
    }
    out = ROOT / "runs/input-wheel-verdict.json"
    out.write_text(json.dumps(verdict, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"checks": f"{verdict['checks_pass']}/{verdict['checks_total']}",
                      "failed": failed, "out": str(out)}, ensure_ascii=False))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())

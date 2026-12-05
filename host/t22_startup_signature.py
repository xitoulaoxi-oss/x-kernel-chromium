"""Classify T22 cold-start evidence without changing the attempt denominator."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re

WINDOWS = re.compile(r"^W2 t=(\d+) procs=(\d+) log=(\d+) wins=(\d+)\s*$", re.M)
ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
CHROMIUM_SEGFAULT = re.compile(
    r"^\[[^\r\n\]]+\][^\r\n]*\bsegfault at [^\r\n]*\bin /usr/lib/chromium/chromium pid=(\d+)\b",
    re.M,
)


def classify(console: str, *, sample_valid: bool, runner_rc: int | None) -> dict:
    console = ANSI.sub("", console)
    lines = console.splitlines()
    window_polls = [
        dict(zip(("seconds", "processes", "log_bytes", "windows"), map(int, match.groups())))
        for match in WINDOWS.finditer(console)
    ]
    markers = {
        "chromium_launched": "W1 started" in lines,
        "window_poll_returned": any(line.startswith("W3 ") for line in lines),
        "cdp_started": any(line.startswith("CDP_CLIENT_BEGIN ") for line in lines),
        "cdp_facts": any(line.startswith("CDP_FACTS ") for line in lines),
        "driver_finished": "RENDERER_RUN_END" in lines,
    }
    blocks = re.findall(r"^CDP_BLOCK reason=(\S+)", console, re.M)
    chrome_log = re.search(r"^CHROME_LOG_BEGIN\s*\n(.*?)^CHROME_LOG_END", console, re.M | re.S)
    process_log = re.search(r"^PS_BEGIN\s*\n(.*?)^PS_END", console, re.M | re.S)
    last_chrome_line = chrome_log[1].strip().splitlines()[-1] if chrome_log and chrome_log[1].strip() else None
    ensure_connected_last = bool(last_chrome_line and "EnsureConnected()" in last_chrome_line)
    network_service = "network.mojom.NetworkService" in process_log[1] if process_log else None
    fault_pids = sorted({int(pid) for pid in CHROMIUM_SEGFAULT.findall(console)})
    lost_window = (any(poll["windows"] > 0 for poll in window_polls)
                   and window_polls[-1]["windows"] == 0)

    if runner_rc != 0:
        category = "TOOL_OR_RUNNER_ERROR"
    elif sample_valid and markers["driver_finished"] and markers["cdp_facts"]:
        category = "COMPLETED"
    elif not sample_valid and fault_pids and lost_window:
        category = "CHROMIUM_SEGFAULT_WITH_WINDOW_LOSS"
    elif markers["driver_finished"]:
        category = "CDP_EVIDENCE_MISSING" if not markers["cdp_facts"] else "MEASUREMENT_INVALID"
    elif (window_polls and not markers["window_poll_returned"]
          and all(poll["windows"] == 0 for poll in window_polls)):
        category = "MODE1_POLL_HANG_SIGNATURE"
    elif ensure_connected_last and network_service is False and window_polls and all(
            poll["windows"] == 0 for poll in window_polls):
        category = "MODE2_EARLY_IPC_SIGNATURE"
    elif markers["cdp_started"]:
        category = "CDP_OR_DRIVER_INCOMPLETE"
    else:
        category = "STARTUP_INCOMPLETE_OTHER"

    return {"category": category, "markers": markers, "window_polls": window_polls,
            "cdp_blocks": blocks, "chrome_log_last": last_chrome_line,
            "network_service_observed": network_service, "ensure_connected_last": ensure_connected_last,
            "chromium_segfault_pids": fault_pids}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("session", type=Path, help="single measure/probes session directory")
    parser.add_argument("--runner-rc", required=True, type=int)
    args = parser.parse_args()
    src = args.session
    sample = json.loads((src / "sample.json").read_text(encoding="utf-8"))
    report = classify((src / "console.log").read_text(encoding="utf-8", errors="replace"),
                      sample_valid=sample["valid"] is True, runner_rc=args.runner_rc)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

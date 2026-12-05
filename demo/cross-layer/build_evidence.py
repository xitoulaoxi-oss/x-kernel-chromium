"""Bundle diagnostic evidence into a standalone guest page."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from secrets import token_urlsafe

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RELEASE = ROOT / "runs/s15-release-complete-36x36-20261118T140649Z"
AUDIT = ROOT / "runs/s15-release-port-audit-20261118T135908Z"
TRACE = ROOT / "runs/t23-next-20261119/summary.json"
SCREEN = ROOT / "runs/t23-championship-20261119/screen-6x6"
CAPABILITY = SCREEN.with_name("webgl-2x2")
TEST = "test_epoll_edge_restore_keeps_waiter_after_two_notifications"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_ledger(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def origin(path):
    return {"path": path.relative_to(ROOT).as_posix(), "sha256": sha256(path.read_bytes()).hexdigest()}


def release():
    ledger = RELEASE / "attempts.jsonl"
    before_path, after_path = AUDIT / "before.log", AUDIT / "after.log"
    before = before_path.read_text(encoding="utf-8")
    after = after_path.read_text(encoding="utf-8")
    failure = re.search(r"^panicked at process/kfd_objects/src/epoll\.rs:[^\n]+\n"
                        r"assertion `left == right` failed\n\s*left: (\d+)\n\s*right: (\d+)",
                        before, re.M)
    passed = re.search(r"^\s+RESULT\s+\S+::" + TEST + r" \.\.\. ok$", after, re.M)
    patch = AUDIT / "regression.patch"
    rows = read_ledger(ledger)
    if (not failure or not passed or TEST not in before or TEST not in patch.read_text(encoding="utf-8")
            or len(rows) != 72):
        raise ValueError("The T23 regression or 72-attempt ledger is incomplete")
    return {"rows": rows, "test": TEST, "expected": int(failure[2]), "before": int(failure[1]),
            "after": int(failure[2]), "before_excerpt": failure[0].strip(), "after_excerpt": passed[0].strip(),
            "sources": [origin(path) for path in (ledger, before_path, after_path, patch)]}


def gpu():
    report = read_json(TRACE)
    stages = []
    for key in ("navigation_startup_detail", "navigation_no_software_gl"):
        trace = report[key]
        if trace["status"] != "TRACE_CAPTURED" or not trace["renderer_window_matched"]:
            raise ValueError("GPU trace is missing its matched renderer window")
        stages.append({
            "page_load_ms": trace["attempt"]["metrics"]["page_load_ms"],
            "dom_window_ms": trace["window_ms"],
            "gpu_sync_ms": trace["events_by_overlap_ms"]["Gpu::EstablishGpuChannelSync"],
            "swangle_failures": trace["swangle_initialization_errors"],
            "gpu_exits": trace["gpu_initialization_exits"],
        })
    summary_path = SCREEN / "summary.json"
    screen = read_json(summary_path) if summary_path.is_file() else None
    sources = [origin(TRACE)]
    if screen:
        ledger = SCREEN / "attempts.jsonl"
        webgl = SCREEN / "webgl-attempts.jsonl"
        raw = read_ledger(ledger)
        capabilities = {row["seq"]: row["webgl"] for row in read_ledger(webgl)}
        rows = [row | {"webgl": capabilities[row["seq"]]} for row in raw]
        if rows != screen["rows"] or len(rows) != 12:
            raise ValueError("GPU summary differs from the measured ledgers")
        sources.extend(origin(path) for path in (summary_path, ledger, webgl, SCREEN / "preflight.json"))
    capability = load_capability(sources)
    return {"trace": stages, "screen": screen, "capability": capability, "sources": sources}


def load_capability(sources):
    summary = CAPABILITY / "summary.json"
    if not summary.is_file():
        return None
    run = read_json(summary)
    ledger = CAPABILITY / "attempts.jsonl"
    webgl = CAPABILITY / "webgl-attempts.jsonl"
    raw = read_ledger(ledger)
    observations = {row["seq"]: row["webgl"] for row in read_ledger(webgl)}
    if len(raw) != 4 or [row | {"webgl": observations[row["seq"]]} for row in raw] != run["rows"]:
        raise ValueError("Capability summary differs from the measured ledgers")
    sources.extend(origin(path) for path in (summary, ledger, webgl, CAPABILITY / "preflight.json"))
    return run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--token-out", type=Path)
    options = parser.parse_args()
    evidence = json.dumps({"schema": 1, "gpu": gpu(), "release": release()},
                          ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    html = (HERE / "index.html").read_text(encoding="utf-8")
    if html.count("<!-- EVIDENCE -->") != 1 or html.count("<!-- PROBE_TOKEN -->") != 1:
        raise ValueError("Expected one evidence slot and one probe token")
    token = token_urlsafe(24) if options.token_out else ""
    options.output.write_text(html.replace("<!-- EVIDENCE -->", evidence)
                              .replace("<!-- PROBE_TOKEN -->", token), encoding="utf-8")
    if options.token_out:
        options.token_out.write_bytes((token + "\n").encode("ascii"))


if __name__ == "__main__":
    main()

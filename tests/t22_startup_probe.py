"""Run bounded T22 cold-start diagnostics from an isolated package copy."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
T22 = ROOT / "submission/local-finals-t22"
sys.path.insert(0, str(ROOT / "host"))
from qmp_memory_export import Qmp
from t22_startup_signature import ANSI, WINDOWS, classify
from verify_t22 import check_assets, evaluate, file_sha256, qemu_running

RUNTIME = (
    "run_staging_vm.py", "manifest.json", "disk.img", "kernel/xk-pss-slice-12.bin",
    "pages/index.html", "guest/cdp-policy.sh", "guest/x1-input.sh", "guest/x2-xorg.sh",
    "guest/y3-jwm-stock.sh", "guest/xkcdp36", "host/qmp_memory_export.py",
    "host/screen_stats.py", "build/20261111/browser/xk-pss-sample12.sh",
    "build/20261111/renderer/xk-main43.sh", "build/20261111/renderer/xk-x4-cdp33.sh",
    "build/20261111/renderer/xk-net-t0.sh", "build/20261111/renderer/xk-mem13.sh",
    "build/20261113/host_cdp_reference.ps1",
)


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


class StartupCapture:
    """Take read-only monitor observations during an unfinished driver run."""
    def __init__(self, path, qmp_port):
        self.path = path
        self.port = qmp_port
        self.last_size = 0
        self.last_progress = time.monotonic()
        self.captured = set()
        self.next_check = 0.0

    def observe(self, console):
        now = time.monotonic()
        if len(console) != self.last_size:
            self.last_size = len(console)
            self.last_progress = now
        if now < self.next_check:
            return
        self.next_check = now + 1
        if b"W1 started" not in console or b"RENDERER_RUN_END" in console:
            return
        text = ANSI.sub("", console.decode("utf-8", "replace"))
        polls = [match.groups() for match in WINDOWS.finditer(text)]
        stationary = len(polls) >= 3 and all(
            row[1:] == polls[-1][1:] and row[3] == "0" for row in polls[-3:])
        if b"CDP_FACTS " in console:
            return
        if now - self.last_progress >= 75:
            reason = "serial_quiet_75s"
        elif stationary:
            reason = "three_unchanged_window_polls"
        else:
            return
        if reason in self.captured:
            return
        self.captured.add(reason)
        snapshot = {"trigger": reason, "quiet_s": round(now - self.last_progress, 3),
                    "last_polls": polls[-3:], "console_bytes": len(console),
                    "scope": "probe", "read_only_qmp": True}
        qmp = None
        try:
            qmp = Qmp(self.port)
            snapshot["status"] = qmp.cmd({"execute": "query-status"})
            snapshot["cpus"] = qmp.cmd({"execute": "query-cpus-fast"})
            snapshot["registers"] = qmp.hmp("info registers -a")
        except (OSError, RuntimeError, ValueError) as exc:
            snapshot["error"] = str(exc)
        finally:
            if qmp:
                qmp.close()
        save(self.path / f"startup-capture-{reason}.json", snapshot)


def make_runner(package):
    runner = package / "run_staging_vm.py"
    content = runner.read_bytes()
    original = content
    if content.count(b"    def pump(seconds, until=None):") != 1 or content.count(
            b'            if pattern and pattern.search(console.decode("utf-8", "replace")):') != 1:
        raise ValueError("T22 runner source changed at the capture insertion points")
    target = repr(str(Path(__file__).resolve().parent))
    hook = (f"    sys.path.insert(0, {target})\n"
            "    from t22_startup_probe import StartupCapture\n"
            "    capture = StartupCapture(OUT, QMP_PORT)\n\n").encode()
    content = content.replace(b"    def pump(seconds, until=None):", hook + b"    def pump(seconds, until=None):", 1)
    marker = b'            if pattern and pattern.search(console.decode("utf-8", "replace")):'
    content = content.replace(marker, b'            if until == "RENDERER_RUN_END":\n'
                              b'                capture.observe(console)\n' + marker, 1)
    runner.write_bytes(content)
    return hashlib.sha256(original).hexdigest(), hashlib.sha256(content).hexdigest()


def run_attempt(package, out, seq, identity):
    vm = f"cold-{seq:02}"
    attempt = out / vm
    attempt.mkdir(exist_ok=False)
    args = [sys.executable, "-B", str(package / "run_staging_vm.py"),
            str(attempt), vm, "preload", "file", "probe"]
    with (attempt / "runner.log").open("wb") as log:
        rc = subprocess.run(args, stdout=log, stderr=subprocess.STDOUT).returncode
    session = attempt / "measure/probes" / vm
    remaining = qemu_running()
    try:
        result = evaluate(session, vm, rc, identity, remaining)
    except (OSError, ValueError, TypeError, KeyError, IndexError) as exc:
        console = session / "console.log"
        result = {"verdict": "FAIL", "runner_rc": rc, "error": str(exc),
                  "startup_signature": classify(console.read_text(errors="replace") if console.is_file() else "",
                                                sample_valid=False, runner_rc=rc)}
    result["qemu_remaining"] = remaining
    result["captures"] = [path.relative_to(out).as_posix() for path in sorted(session.glob("startup-capture-*.json"))]
    save(attempt / "acceptance.json", result)
    return {"seq": seq, "evidence": attempt.relative_to(out).as_posix(),
            "verdict": result["verdict"], "category": result["startup_signature"]["category"],
            "runner_rc": rc, "qemu_remaining": remaining, "captures": result["captures"]}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--attempts", type=int, default=3)
    args = ap.parse_args()
    if args.attempts <= 0 or qemu_running():
        raise SystemExit("Pass a positive attempt count and start with no active QEMU")
    out = args.out.resolve()
    if out.is_relative_to(T22) or out.is_relative_to(ROOT / "submission/local-archive"):
        raise SystemExit("Choose a fresh diagnostic path outside protected assets")
    identity = check_assets(T22)
    out.mkdir(parents=True)
    package = out / "package"
    original = {}
    for rel in RUNTIME:
        src, dst = T22 / rel, package / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        original[rel] = file_sha256(src)
        if file_sha256(dst) != original[rel]:
            raise SystemExit(f"Package copy differs: {rel}")
    runner_before, runner_after = make_runner(package)
    save(out / "plan.json", {"scope": "probe", "planned_attempts": args.attempts,
                             "runtime_sha256": original, "runner_before": runner_before,
                             "diagnostic_runner": runner_after, "merge_allowed": False,
                             "capture_only": "read-only QMP when quiet for 75s or three matching window polls"})
    rows = []
    with (out / "attempts.jsonl").open("x", encoding="utf-8") as ledger:
        for seq in range(1, args.attempts + 1):
            if qemu_running():
                break
            row = run_attempt(package, out, seq, identity)
            rows.append(row)
            ledger.write(json.dumps(row, ensure_ascii=False) + "\n")
            ledger.flush()
            print(json.dumps(row, ensure_ascii=False), flush=True)
    final = {"planned": args.attempts, "completed": len(rows),
             "categories": Counter(row["category"] for row in rows),
             "source_assets_unchanged": all(file_sha256(T22 / rel) == sha for rel, sha in original.items()),
             "qemu_remaining": qemu_running(), "scope": "probe", "merge_allowed": False}
    save(out / "summary.json", final)
    print(json.dumps(final), flush=True)
    return int(len(rows) != args.attempts or final["qemu_remaining"] or not final["source_assets_unchanged"])


if __name__ == "__main__":
    raise SystemExit(main())

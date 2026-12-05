#!/usr/bin/env python3
"""Run and verify a fresh T22 or T23 preload session on Windows."""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from uuid import uuid4

from memory_gate import BUDGET, validate as validate_memory
from t22_startup_signature import classify

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PACKAGE = ROOT / "submission/local-finals-t22"
PROFILES = {"t22": "t22-parallel-preload", "t23": "t23-s15-retained-registration"}
RELEASE_LOCATIONS = (
    "submission/local-finals-t22",
    "submission/local-finals-t23",
    "submission/local-finals-t20",
    "submission/local-archive/local-finals-t20",
)
URL = "file:///usr/share/kiosk/official/index.html"
METRICS = ("first_frame_s", "page_load_ms", "renderer_create_s", "peak_pss_kb")


def read_json(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Expected an object in {path}")
    return data


def file_sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def check_assets(package: Path, candidate_id: str = PROFILES["t22"]) -> dict[str, str]:
    manifest = read_json(package / "manifest.json")
    candidate, = [row for row in manifest["candidates"] if row["id"] == candidate_id]
    assets = {"kernel": candidate["bin"], "disk": candidate["disk"]}
    page, = [row for row in manifest["evidence"] if row["path"] == "evidence/rootfs-index.html"]
    assets["page"] = {**page, "path": "pages/index.html"}
    kernel = Path(manifest.get("boot_kernel", "kernel/xk-pss-slice-12.bin"))
    if kernel.parent != Path("kernel") or kernel.suffix != ".bin":
        raise ValueError("The boot kernel must be a .bin file under kernel/")
    paths = {"kernel": kernel.as_posix(), "disk": "disk.img", "page": "pages/index.html"}
    for key, relative in paths.items():
        path = package / relative
        asset = assets[key]
        if (asset["path"] != relative or not path.is_file() or path.stat().st_size != asset["bytes"]
                or file_sha256(path) != asset["sha256"]):
            raise ValueError(f"Delivery asset missing or mismatched: {path}")
    for asset in manifest.get("runtime", []):
        path = (package / asset["path"]).resolve()
        if (not path.is_relative_to(package.resolve()) or not path.is_file()
                or path.stat().st_size != asset["bytes"] or file_sha256(path) != asset["sha256"]):
            raise ValueError(f"Delivery runtime file missing or mismatched: {path}")
    return {key: asset["sha256"] for key, asset in assets.items()}


class QemuProbeUnavailable(RuntimeError):
    """No reliable process-list interface answered; this is an environment failure."""


def _tasklist_probe() -> bool:
    result = subprocess.check_output(["tasklist", "/FO", "CSV", "/NH"], text=True, errors="replace")
    return any(row and row[0].lower().startswith("qemu-system-")
               for row in csv.reader(result.splitlines()))


def _powershell_probe() -> bool:
    result = subprocess.check_output(
        ["powershell", "-NoProfile", "-Command",
         "(Get-Process -Name qemu-system* -ErrorAction SilentlyContinue | Measure-Object).Count"],
        text=True, errors="replace")
    return int((result or "").strip() or "0") > 0


def _pgrep_probe() -> bool:
    result = subprocess.run(["pgrep", "-f", "qemu-system-aarch64"], capture_output=True, text=True)
    if result.returncode == 0:
        return True
    if result.returncode == 1:
        return False
    raise OSError(f"pgrep returned {result.returncode}: {result.stderr.strip()}")


def qemu_probe(runners=None) -> dict:
    """Return running / idle / unavailable, keeping the interface that answered."""
    if runners is None:
        runners = ([("tasklist", _tasklist_probe), ("powershell", _powershell_probe)]
                   if os.name == "nt" else [("pgrep", _pgrep_probe)])
    errors = []
    for name, runner in runners:
        try:
            running = runner()
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
            errors.append(f"{name}: {exc}")
            continue
        return {"state": "running" if running else "idle", "source": name,
                "detail": "QEMU process found" if running else "0 processes"}
    return {"state": "unavailable", "source": None,
            "detail": "no reliable process probe: " + "; ".join(errors)}


def qemu_running() -> bool:
    report = qemu_probe()
    if report["state"] == "unavailable":
        raise QemuProbeUnavailable(report["detail"])
    return report["state"] == "running"


def check_output_directory(out: Path, package: Path) -> Path:
    out = out.resolve()
    message = "Choose an output directory outside the delivery packages."
    if out.is_relative_to(package) or any(
            out.is_relative_to((ROOT / location).resolve()) for location in RELEASE_LOCATIONS):
        raise ValueError(message)

    # A copied verifier has no repository root. Recognize other deliveries
    # along the resolved destination by their recorded package identity.
    for directory in (out, *out.parents):
        try:
            manifest = read_json(directory / "manifest.json")
        except (OSError, ValueError):
            continue
        if (manifest.get("schema") == "xk-local-finals-delivery/1"
                and manifest.get("delivery_dir") in RELEASE_LOCATIONS):
            raise ValueError(message)
    return out


def official_url(facts: dict, console: str) -> bool:
    if facts.get("page_url"):
        return facts["page_url"] == URL
    frame, loader = facts.get("frame"), facts.get("loader")
    if not frame or not loader:
        return False
    target = f'"id":"{frame}","loaderId":"{loader}","url":"{URL}"'
    return any(line.startswith("CDP_DIAG frame_tree_head=") and target in line
               for line in console.splitlines())


def positive(value: object) -> bool:
    return type(value) in (float, int) and math.isfinite(value) and value > 0


def evaluate(session: Path, run_id: str, runner_rc: int, identity: dict[str, str], qemu_left: bool) -> dict:
    sample = read_json(session / "sample.json")
    shutdown = read_json(session / "shutdown.json")
    console = (session / "console.log").read_text(encoding="utf-8", errors="replace")
    anchors = sample["anchors"]
    facts = anchors["cdp_facts"]
    nonce = sample["nonce"]
    raw_metrics = sample["metrics"]
    metrics = {key: raw_metrics[key] if positive(raw_metrics.get(key)) else None for key in METRICS}
    net_t0 = anchors["net_t0"]
    anchors_match = len(net_t0) == 1 and net_t0[0][1] == "preload"
    memory = validate_memory(session / "guest-mem.log",
                             float(net_t0[0][0]) if anchors_match else None,
                             anchors["load_end"], require_anchors=True)
    rounds = re.findall(r"^PSS_ROUND .*?incomplete=(\d+) total_pss_kb=(\d+)", console, re.M)
    pss = metrics["peak_pss_kb"]
    checks = {
        "fresh_sample": runner_rc == 0 and sample["valid"] is True and sample["vm"] == run_id
                        and sample["arm"] == "preload" and sample["scope"] == "PROBE_NAVIGATION",
        "t22_profile": sample["environment"]["kernel_sha256"] == identity["kernel"]
                       and sample["environment"]["page_sha256"] == identity["page"]
                       and "NET_PRELOAD_JOINED rc=0" in console.splitlines() and anchors_match,
        "page_and_renderer": bool(nonce) and facts.get("nonce") == nonce
                             and facts.get("ready_state") == "complete" and official_url(facts, console)
                             and any(row.get("nonce") == nonce and row.get("role") == "renderer"
                                     for row in anchors["real_markers"]),
        "screenshot": sample["first_frame_evidence"]["valid"] is True
                      and (session / "frames/final.png").is_file(),
        "metrics": all(positive(value) for value in metrics.values()),
        "pss": len(rounds) == sample["pss_rounds"] and len(rounds) >= 5
               and all(incomplete == "0" for incomplete, _ in rounds)
               and max(int(total) for _, total in rounds) == pss and pss * 1024 <= BUDGET,
        "r55_memory": memory["valid"] is True,
        "shutdown": shutdown["qmp_quit"] is True and shutdown["exit_code"] == 0
                    and positive(shutdown["shutdown_s"]) and shutdown["shutdown_s"] <= 5
                    and shutdown["within_5s"] is True and not qemu_left,
    }
    passed = all(checks.values())
    return {"run_id": run_id, "verdict": "PASS" if passed else "FAIL",
            "runner_rc": runner_rc, "checks": checks, "metrics": metrics,
            "runner_reasons": sample["invalid_reasons"], "memory_gate": memory, "shutdown": shutdown,
            "startup_signature": classify(console, sample_valid=passed, runner_rc=runner_rc)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=PROFILES, default="t22", help="release profile")
    parser.add_argument("--package", type=Path, help="override the package directory")
    parser.add_argument("--out", type=Path, help="parent for new run directories")
    parser.add_argument("--check-only", action="store_true", help="verify package assets without starting QEMU")
    args = parser.parse_args()
    try:
        default_package = DEFAULT_PACKAGE if args.profile == "t22" else ROOT / "submission/local-finals-t23"
        package = (args.package or default_package).resolve()
        identity = check_assets(package, PROFILES[args.profile])
        print(f"{args.profile.upper()} package SHA-256 verified.", flush=True)
        if args.check_only:
            return 0
        if sys.platform != "win32":
            raise ValueError("This staging runner requires a Windows host.")
        if not (Path(r"C:\Program Files\qemu\qemu-system-aarch64.exe").is_file()
                or shutil.which("qemu-system-aarch64")):
            raise ValueError("QEMU AArch64 executable is missing.")
        if qemu_running():
            raise ValueError("An existing QEMU session is active.")
        out = check_output_directory(args.out or ROOT / "runs" / args.profile, package)
        run_id = datetime.now(timezone.utc).strftime(f"{args.profile}-%Y%m%dT%H%M%SZ-") + uuid4().hex[:8]
        run = out / run_id
        run.mkdir(parents=True, exist_ok=False)
        print(f"Fresh session: {run}", flush=True)
        env = {key: val for key, val in os.environ.items()
               if key.lower() not in {"http_proxy", "https_proxy", "all_proxy", "no_proxy"}}
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        command = [sys.executable, "-B", str(package / "run_staging_vm.py"),
                   str(run), run_id, "preload", "file", "probe"]
        with (run / "runner.log").open("xb") as log:
            rc = subprocess.run(command, cwd=package, env=env, stdout=log, stderr=subprocess.STDOUT).returncode
        session = run / "measure/probes" / run_id
        try:
            result = evaluate(session, run_id, rc, identity, qemu_running())
        except (OSError, ValueError, TypeError, KeyError, IndexError, subprocess.SubprocessError) as exc:
            result = {"run_id": run_id, "runner_rc": rc, "verdict": "FAIL",
                      "runner_reasons": [f"Could not evaluate fresh evidence: {exc}"]}
        result["asset_sha256"] = identity
        report = run / "acceptance.json"
        report.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print(f"{result['verdict']} {report}", flush=True)
        return 0 if result["verdict"] == "PASS" else 1
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as exc:
        print(f"Preflight failed: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())

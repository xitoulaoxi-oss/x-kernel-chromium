#!/usr/bin/env python3
"""Run the frozen T23 distribution on an Apple Silicon Mac."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from uuid import uuid4


HERE = Path(__file__).resolve().parent
RUNNER = "run_staging_vm.py"
LINUX_TOOLS = "host/t23_linux_host.py"
VERIFIER = "host/verify_t22.py"


def load_package(package, mode):
    manifest_path = package / "manifest.json"
    manifest_raw = manifest_path.read_bytes()
    manifest = json.loads(manifest_raw)
    if manifest.get("delivery_dir") != "submission/local-finals-t23":
        raise ValueError("Select an unpacked T23 delivery package.")
    if mode not in manifest.get("launch_modes", []):
        raise ValueError(f"The selected T23 package does not declare {mode}.")
    runtime = {asset["path"]: asset for asset in manifest["runtime"]}
    for relative in (RUNNER, LINUX_TOOLS, VERIFIER):
        path = (package / relative).resolve()
        asset = runtime.get(relative)
        if (not asset or not path.is_relative_to(package) or not path.is_file()
                or path.stat().st_size != asset["bytes"]
                or hashlib.sha256(path.read_bytes()).hexdigest() != asset["sha256"]):
            raise ValueError(f"Missing or mismatched {relative}. Use the complete recipient-r2 T23 package.")
    sys.path.insert(0, str(package / "host"))
    import t23_linux_host as tools
    verifier = tools.package_verifier(package)
    identity = verifier["check_assets"](package, verifier["PROFILES"]["t23"])
    return tools, verifier, identity, hashlib.sha256(manifest_raw).hexdigest()


def finish_qemu(process, endpoint, accelerator):
    """Query the accelerator on the owned QMP socket before ending this process."""
    from t23_linux_host import Monitor, connect

    report = dict(accelerator_verified=False, query_accelerators=None, qmp_quit=False,
                  qmp_quit_sent=False, qmp_quit_ack=False, shutdown_s=None,
                  within_5s=False, exit_code=None)
    if process is None:
        return report
    started = time.monotonic()
    try:
        with Monitor(connect(endpoint, process, 2)) as qmp:
            try:
                report["query_accelerators"] = qmp.command("query-accelerators")
                report["accelerator_verified"] = report["query_accelerators"]["enabled"] == accelerator
            except (OSError, EOFError, RuntimeError, ValueError, KeyError, TypeError) as error:
                report["accelerator_error"] = str(error)
            request = qmp.send("quit")
            report["qmp_quit_sent"] = True
            try:
                qmp.reply(request)
                report["qmp_quit_ack"] = True
            except (EOFError, ConnectionResetError) as error:
                report["qmp_quit_response_closed"] = type(error).__name__
    except (OSError, EOFError, RuntimeError, ValueError, KeyError) as error:
        report["qmp_error"] = str(error)

    try:
        process.wait(timeout=max(.01, 5 - (time.monotonic() - started)))
        report["within_5s"] = time.monotonic() - started <= 5
    except subprocess.TimeoutExpired:
        report["forced_cleanup"] = True
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
    report.update(shutdown_s=round(max(time.monotonic() - started, .001), 3),
                  exit_code=process.returncode)
    report["qmp_quit"] = (report["qmp_quit_sent"] and "qmp_error" not in report
                          and (report["qmp_quit_ack"] or "qmp_quit_response_closed" in report)
                          and report["exit_code"] == 0 and report["within_5s"])
    return report


def probe_accelerator(qemu, accelerator, cpu, machine, run):
    supported = subprocess.check_output([qemu, "-accel", "help"], text=True, timeout=15)
    if accelerator not in supported.split():
        raise ValueError(f"QEMU does not expose {accelerator}.")
    with tempfile.TemporaryDirectory(prefix="xk-qmp-", dir="/tmp") as temporary:
        address = str(Path(temporary) / "qmp.sock")
        command = [qemu, "-M", machine, "-cpu", cpu, "-accel", accelerator,
                   "-m", "4G", "-smp", "4", "-S", "-display", "none", "-nodefaults",
                   "-monitor", "none", "-serial", "none",
                   "-qmp", f"unix:{address},server=on,wait=off"]
        with (run / "qemu-probe.log").open("xb") as log:
            process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT)
            return finish_qemu(process, address, accelerator)


def adapt_runner(tools, source, qemu, accelerator, cpu, machine):
    source = tools.adapt_runner(source, qemu, accelerator, cpu, machine)
    source = tools.replace_once(source, "from t23_linux_host import finish_qemu",
                                f"sys.path.insert(0, {str(HERE)!r})\n"
                                "from t23_macos_host import finish_qemu\n"
                                "sys.path.pop(0)")
    source = tools.replace_once(source, 'ThreadingHTTPServer(("0.0.0.0", HTTP_PORT)',
                                'ThreadingHTTPServer(("127.0.0.1", HTTP_PORT)')
    compile(source, RUNNER, "exec")
    return source


def run_session(tools, verifier, package, run, preflight, mode, identity):
    run_id = run.name
    source = adapt_runner(tools, (package / RUNNER).read_text(encoding="utf-8"),
                          preflight["qemu_path"], preflight["accel"], preflight["cpu"],
                          preflight["machine"])
    (run / "effective-runner.py").write_text(source, encoding="utf-8")
    with tempfile.TemporaryDirectory(prefix="xk-t23-mac-") as temporary:
        stage = Path(temporary)
        for item in ("kernel", "disk.img", "pages", "build", "host", "guest"):
            asset = package / item
            (stage / item).symlink_to(asset, target_is_directory=asset.is_dir())
        script = stage / RUNNER
        script.write_text(source, encoding="utf-8")
        command = [sys.executable, "-B", str(script), str(run), run_id, "preload", "file", "probe"]
        if mode == "fast-2d":
            command.append("--fast-2d")
        with (run / "runner.log").open("xb") as log:
            rc = subprocess.run(command, cwd=stage, stdout=log, stderr=subprocess.STDOUT).returncode

    session = run / "measure" / "probes" / run_id
    try:
        result = verifier["evaluate"](session, run_id, rc, identity, False)
        observed = verifier["read_json"](session / "sample.json")["environment"]["launch_mode"]
        result["observed_launch_mode"] = observed
        result["checks"]["launch_mode"] = observed == mode
        result["checks"]["accelerator"] = result["shutdown"]["accelerator_verified"] is True
    except (OSError, ValueError, KeyError, TypeError) as error:
        result = dict(run_id=run_id, runner_rc=rc, checks={"runner_evidence": False},
                      evidence_error=str(error))
    try:
        after = verifier["check_assets"](package, verifier["PROFILES"]["t23"])
        manifest_after = verifier["file_sha256"](package / "manifest.json")
        result["checks"]["assets_after"] = (
            after == identity and manifest_after == preflight["manifest_sha256"])
    except (OSError, ValueError, KeyError) as error:
        result["checks"]["assets_after"] = False
        result["assets_after_error"] = str(error)
    result["verdict"] = "PASS" if all(result["checks"].values()) else "FAIL"
    tools.write_json(run / "acceptance.json", result)
    print(f'{result["verdict"]} {run / "acceptance.json"}')
    return 0 if result["verdict"] == "PASS" else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", type=Path, default=HERE / "local-finals-t23",
                        help="unpacked recipient-r2 T23 directory")
    parser.add_argument("--out", type=Path, default=Path.home() / "t23-mac-results")
    parser.add_argument("--accel", choices=("hvf", "tcg"), default="hvf")
    parser.add_argument("--gic-version", choices=("2", "3"), default="3")
    parser.add_argument("--fast-2d", action="store_true")
    parser.add_argument("--check-only", action="store_true",
                        help="verify the package and probe the accelerator with a paused VM")
    args = parser.parse_args()
    if sys.platform != "darwin" or platform.machine().lower() not in ("arm64", "aarch64"):
        raise ValueError("Run this launcher with native Apple Silicon Python on macOS.")
    if sys.version_info < (3, 11):
        raise ValueError("Use Python 3.11 or newer.")
    qemu = shutil.which("qemu-system-aarch64")
    if qemu is None:
        raise ValueError("qemu-system-aarch64 is missing from PATH.")
    if not args.check_only:
        from PIL import Image  # noqa: F401
    package = args.package.resolve()
    mode = "fast-2d" if args.fast_2d else "standard"
    tools, verifier, identity, manifest_sha256 = load_package(package, mode)
    out = verifier["check_output_directory"](args.out, package)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    label = "check" if args.check_only else mode
    run = out / f"t23-mac-{args.accel}-{label}-{timestamp}-{uuid4().hex[:8]}"
    run.mkdir(parents=True)
    cpu = "host" if args.accel == "hvf" else "cortex-a72"
    machine = f"virt,gic-version={args.gic_version}"
    preflight = dict(accel=args.accel, launch_mode=mode, cpu=cpu, machine=machine,
                     qemu_path=qemu, host=platform.platform(), host_arch=platform.machine(),
                     package=str(package), manifest_sha256=manifest_sha256, assets=identity)
    try:
        preflight["qemu_version"] = subprocess.check_output(
            [qemu, "--version"], text=True, timeout=15).splitlines()[0]
        probe = probe_accelerator(qemu, args.accel, cpu, machine, run)
        preflight["probe"] = probe
        preflight["verdict"] = "PASS" if probe["accelerator_verified"] and probe["qmp_quit"] else "FAIL"
    except (OSError, ValueError, IndexError, subprocess.SubprocessError) as error:
        preflight.update(verdict="FAIL", error=str(error))
    tools.write_json(run / "preflight.json", preflight)
    print(f'{preflight["verdict"]} {run / "preflight.json"}', flush=True)
    if preflight["verdict"] != "PASS":
        return 2
    if args.check_only:
        return 0
    return run_session(tools, verifier, package, run, preflight, mode, identity)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ImportError, RuntimeError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        print(f"T23 macOS launcher failed: {error}", file=sys.stderr)
        sys.exit(2)

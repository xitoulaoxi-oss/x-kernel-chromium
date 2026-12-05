"""Explicitly run the standalone ARM64 video-scaling benchmark after a T23 smoke."""

from argparse import ArgumentParser
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import runpy
import subprocess
import sys


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def replace_once(source, old, new):
    if source.count(old) != 1:
        raise ValueError(f"Unsupported T23 runner layout: {old!r}")
    return source.replace(old, new)


def child(runner, binary, out, session):
    source = runner.read_text(encoding="utf-8")
    asset = f"files.append((pathlib.Path({str(binary)!r}), 'video-scale-aarch64'))"
    source = replace_once(source, "for src, name in files:", asset + "\nfor src, name in files:")
    probe = r'''    if finished and frame_result.get("file"):
        pump(1.5)
        command = (
            f"wget -q -O /tmp/xk-video-scale http://10.0.2.2:{HTTP_PORT}/video-scale-aarch64 && "
            "chmod 755 /tmp/xk-video-scale && "
            "printf '%s  %s\\n' BINARY_DIGEST /tmp/xk-video-scale | sha256sum -c - && "
            "/tmp/xk-video-scale --bench; echo XK_VIDEO_SCALE_DONE=$?\n"
        )
        sock.sendall(command.encode())
        if not pump(250, r"(?m)^XK_VIDEO_SCALE_DONE=\d+\r?$"):
            (OUT / "video-scale-error.txt").write_text("Guest benchmark did not return\n", encoding="utf-8")
'''
    source = replace_once(source, "finally:\n    stop_evt.set()", probe.replace("BINARY_DIGEST", digest(binary))
                          + "finally:\n    stop_evt.set()")
    (out / "effective-runner.py").write_text(source, encoding="utf-8")
    sys.argv = [str(runner), str(out), session, "preload", "file", "probe"]
    exec(compile(source, str(runner), "exec"), {"__file__": str(runner), "__name__": "__main__"})


def main():
    if len(sys.argv) == 6 and sys.argv[1] == "--child":
        child(*(Path(value) for value in sys.argv[2:5]), sys.argv[5])
        return 0
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--package", type=Path, required=True)
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    package, binary = args.package.resolve(), args.binary.resolve()
    out = args.out.resolve()
    with binary.open("rb") as stream:
        header = stream.read(20)
    if header[:6] != b"\x7fELF\x02\x01" or header[18:20] != b"\xb7\x00":
        raise ValueError("The guest benchmark requires a Linux AArch64 executable")
    sys.path.insert(0, str(package / "host"))
    verifier = runpy.run_path(str(package / "host/verify_t22.py"))
    verifier["check_output_directory"](out, package)
    if verifier["qemu_running"]():
        raise RuntimeError("The standalone video benchmark requires idle QEMU")
    profile = verifier["PROFILES"]["t23"]
    assets = verifier["check_assets"](package, profile)
    manifest = digest(package / "manifest.json")
    out.mkdir()
    session = datetime.now(timezone.utc).strftime("video-scale-%Y%m%dT%H%M%SZ")
    with (out / "runner.log").open("xb") as log:
        command = [sys.executable, "-B", __file__, "--child", str(package / "run_staging_vm.py"),
                   str(binary), str(out), session]
        rc = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT).returncode
    state = out / "measure/probes" / session
    report = verifier["evaluate"](state, session, rc, assets, verifier["qemu_running"]())
    report.update(frozen_assets_match=verifier["check_assets"](package, profile) == assets,
                  manifest_match=digest(package / "manifest.json") == manifest,
                  binary_sha256=digest(binary))
    text = (state / "console.log").read_text(encoding="utf-8", errors="replace")
    matches = re.findall(r'^\{"status":"PASS","verified_pairs":12,.*\}$', text, re.M)
    report["benchmark_pass"] = len(matches) == 1 and bool(
        re.search(r"(?m)^XK_VIDEO_SCALE_DONE=0$", text))
    if report["benchmark_pass"]:
        report["benchmark"] = json.loads(matches[0])
    report["verdict"] = "PASS" if (report["verdict"] == "PASS" and report["frozen_assets_match"]
                                  and report["manifest_match"] and report["benchmark_pass"]) else "FAIL"
    (out / "result.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(report["verdict"], state)
    return 0 if report["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())

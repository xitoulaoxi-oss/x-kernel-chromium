#!/usr/bin/env python3
"""Run the frozen T23 package from Linux with explicit accelerator evidence."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import re
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import time
from uuid import uuid4
from t24_compat import is_relative, sha256_stream


HERE = Path(__file__).resolve().parent
# When this file lives inside a delivery package (host/t23_linux_host.py), the
# package root is the parent.  The repository-root copy keeps the old layout.
LOCAL_PACKAGE = HERE.parent if (HERE.parent / 'manifest.json').is_file() else None
ROOT = LOCAL_PACKAGE.parent if LOCAL_PACKAGE else HERE.parent
DEFAULT_PACKAGE = LOCAL_PACKAGE or (ROOT / 'submission/local-finals-t23')
DEFAULT_OUT = (LOCAL_PACKAGE.parent / 'runs/t23-linux') if LOCAL_PACKAGE else (ROOT / 'runs/t23-linux')


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')


class Monitor:
    def __init__(self, conn):
        self.conn = conn
        self.events = []
        self.sequence = 0

    def __enter__(self):
        self.stream = self.conn.makefile('rb')
        try:
            if 'QMP' not in self.receive():
                raise ValueError('Invalid QMP greeting')
            self.command('qmp_capabilities')
        except Exception:
            self.stream.close()
            self.conn.close()
            raise
        return self

    def __exit__(self, *_):
        self.stream.close()
        self.conn.close()

    def receive(self):
        line = self.stream.readline()
        if not line:
            raise EOFError('QMP closed the stream')
        return json.loads(line)

    def send(self, execute):
        self.sequence += 1
        self.conn.sendall((json.dumps({'execute': execute, 'id': self.sequence}) + '\r\n').encode())
        return self.sequence

    def reply(self, ident):
        while True:
            message = self.receive()
            if message.get('event') == 'SHUTDOWN':
                self.events.append(message)
            if message.get('id') == ident:
                if 'error' in message:
                    raise RuntimeError(message['error'])
                return message['return']

    def command(self, execute):
        return self.reply(self.send(execute))


def connect(destination, process, timeout):
    deadline = time.monotonic() + timeout
    while process.poll() is None:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        connection = socket.socket(socket.AF_UNIX if isinstance(destination, str) else socket.AF_INET)
        connection.settimeout(min(2, remaining))
        try:
            connection.connect(destination)
            return connection
        except OSError:
            connection.close()
            time.sleep(.05)
    raise OSError('Cannot connect to the launched QEMU monitor')


def finish_qemu(process, endpoint, accelerator):
    report = dict(qmp_quit=False, qmp_quit_sent=False, qmp_quit_ack=False, query_kvm=None,
                  accelerator_verified=False, shutdown_s=None, within_5s=False, exit_code=None)
    if process is None:
        return report
    started = time.monotonic()
    try:
        with Monitor(connect(endpoint, process, 2)) as qmp:
            report['status_before_quit'] = qmp.command('query-status')
            report['query_kvm'] = qmp.command('query-kvm')
            number = qmp.send('quit')
            report['qmp_quit_sent'] = True
            try:
                qmp.reply(number)
                report['qmp_quit_ack'] = True
            except (EOFError, ConnectionResetError) as error:
                report['qmp_quit_response_closed'] = type(error).__name__
            report['qmp_events'] = qmp.events
    except (OSError, EOFError, RuntimeError, ValueError, KeyError) as error:
        report['qmp_error'] = str(error)
    try:
        process.wait(timeout=max(.01, 5 - (time.monotonic() - started)))
        report['within_5s'] = time.monotonic() - started <= 5
    except subprocess.TimeoutExpired:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        report['forced_cleanup'] = True
    report.update(shutdown_s=round(max(time.monotonic() - started, .001), 3), exit_code=process.returncode)
    kvm = report['query_kvm']
    if kvm:
        report['accelerator_verified'] = (kvm.get('present') is True and kvm.get('enabled') is True
                                          if accelerator == 'kvm' else kvm.get('enabled') is False)
    # QEMU may close the connection before the quit reply. This path requires a
    # successful send, the authenticated monitor, and the owned process exiting 0.
    report['qmp_quit'] = (report['qmp_quit_sent'] and 'qmp_error' not in report and
                          (report['qmp_quit_ack'] or 'qmp_quit_response_closed' in report) and
                          report['exit_code'] == 0 and report['within_5s'])
    return report


def verified_platform(qemu, accelerator, cpu, machine):
    if accelerator == 'kvm':
        if platform.machine().lower() not in ('aarch64', 'arm64'):
            raise ValueError(f'AArch64 KVM requires an ARM64 Linux host; detected {platform.machine()}')
        device = Path('/dev/kvm')
        if not device.exists() or not stat.S_ISCHR(device.stat().st_mode) or not os.access(device, os.R_OK | os.W_OK):
            raise ValueError('The current user needs read/write access to /dev/kvm')
    supported = subprocess.check_output([qemu, '-accel', 'help'], text=True)
    if accelerator not in supported.splitlines():
        raise ValueError(f'{qemu} does not expose the {accelerator} accelerator')
    with tempfile.TemporaryDirectory(prefix='xk-check-') as tmp:
        address = str(Path(tmp) / 'qmp.sock')
        with (Path(tmp) / 'qemu.log').open('w+b') as log:
            process = subprocess.Popen([qemu, '-M', machine, '-cpu', cpu, '-accel', accelerator,
                                        '-snapshot', '-S', '-display', 'none', '-nodefaults', '-monitor', 'none',
                                        '-serial', 'none', '-qmp', f'unix:{address},server=on,wait=off'],
                                       stdout=log, stderr=subprocess.STDOUT)
            result = finish_qemu(process, address, accelerator)
            if not result['accelerator_verified'] or not result['qmp_quit']:
                log.seek(0)
                raise ValueError(f'QEMU accelerator probe failed: {result}; {log.read().decode(errors="replace")}')
            return result


def replace_once(source, anchor, replacement):
    if source.count(anchor) != 1:
        raise ValueError(f'Unexpected T23 runner source at {anchor[:70]!r}')
    return source.replace(anchor, replacement)


def live_progress(stage):
    print(f'XK_PROGRESS {stage}', flush=True)


class LiveSerial:
    """Forward measurement milestones without changing the saved console."""

    def __init__(self):
        self.pending = b''
        self.renderer_ready = False

    def feed(self, chunk):
        lines = (self.pending + chunk).split(b'\n')
        self.pending = lines.pop()[-8192:]
        for line in lines:
            if line.startswith(b'CDP_FACTS ') and not self.renderer_ready:
                self.renderer_ready = True
                live_progress('sampling')
            if line.startswith((b'NET_T0 ', b'CDP_DIAG time_origin_ms=', b'XK_RENDERER_READY ',
                                b'PSS_ROUND ', b'MEMEND ', b'RENDERER_RUN_END')):
                text = line.split(b' list=', 1)[0].decode('utf-8', errors='replace').strip()
                print(f'[guest] {text}', flush=True)


def adapt_runner(source, qemu, accelerator, cpu, machine, live=False):
    source = replace_once(source, 'from qmp_memory_export import Qmp  # noqa: E402',
                          f'from qmp_memory_export import Qmp  # noqa: E402\n'
                          f'sys.path.insert(0, {str(HERE)!r})\nfrom t23_linux_host import finish_qemu')
    qemu_start = source.index('QEMU = pathlib.Path(')
    qemu_end = source.index('\nR = REPO', qemu_start)
    source = source[:qemu_start] + f'QEMU = pathlib.Path({qemu!r})' + source[qemu_end:]
    source = replace_once(source, 'str(QEMU), "-M", "virt", "-cpu", "cortex-a72",',
                          f'str(QEMU), "-M", {machine!r}, "-cpu", {cpu!r},')
    source = replace_once(source, '"-accel", "tcg", "-kernel"', f'"-accel", {accelerator!r}, "-kernel"')
    source = replace_once(source, '"accel": "tcg (pure software, no KVM/HVF)"', f'"accel": {accelerator!r}')
    if 'pathlib.Path(src).is_relative_to(REPO)' in source:
        source = replace_once(source, 'pathlib.Path(src).is_relative_to(REPO)',
                              '(src == REPO or REPO in src.parents)')
    start = source.index('    shutdown = {"qmp_quit": False')
    end = source.index('    (OUT / "shutdown.json")', start)
    source = source[:start] + (f'    shutdown = finish_qemu(proc, ("127.0.0.1", QMP_PORT), {accelerator!r})\n'
                              '    exit_code = shutdown["exit_code"]\n') + source[end:]
    if live:
        source = replace_once(source, 'from t23_linux_host import finish_qemu',
                              'from t23_linux_host import LiveSerial, finish_qemu, live_progress')
        source = replace_once(source, 'console = bytearray()',
                              'console = bytearray()\nlive_serial = LiveSerial()')
        source = replace_once(source, '                    console.extend(chunk)',
                              '                    console.extend(chunk)\n                    live_serial.feed(chunk)')
        # QEMU can print the shell prompt before the serial client connects.
        # Probe early and retry briefly while the shell starts.
        source = replace_once(source, '    ready = pump(180, r"kylin-x:.*[#$]")',
                              '    prompt = r"kylin-x:.*[#$]"\n'
                              '    prompt_deadline = time.monotonic() + 180\n'
                              '    probe_deadline = time.monotonic() + 3\n'
                              '    ready = pump(0.25, prompt)\n'
                              '    while not ready and time.monotonic() < probe_deadline:\n'
                              '        sock.sendall(b"\\n")\n'
                              '        ready = pump(0.25, prompt)\n'
                              '    if not ready:\n'
                              '        ready = pump(max(0, prompt_deadline - time.monotonic()), prompt)')
        source = replace_once(source, '    commands = [',
                              "    live_progress('workload')\n    commands = [")
        source = replace_once(source, '    frame_result.update(screendump_once("final.png"))',
                              "    live_progress('collect')\n"
                              '    frame_result.update(screendump_once("final.png"))')
    compile(source, 'T23 Linux staging runner', 'exec')
    return source


def package_verifier(package):
    sys.path.insert(0, str(package / 'host'))
    path = package / 'host/verify_t22.py'
    source = path.read_text(encoding='utf-8')
    replacements = {
        'hashlib.file_digest(stream, "sha256").hexdigest()': 'sha256_stream(stream)',
        'path.is_relative_to(package.resolve())': 'is_relative(path, package.resolve())',
        'out.is_relative_to(package)': 'is_relative(out, package)',
        'out.is_relative_to((ROOT / location).resolve())': 'is_relative(out, (ROOT / location).resolve())',
    }
    for old, new in replacements.items():
        source = replace_once(source, old, new)
    namespace = {'__file__': str(path), '__name__': '_t24_verify',
                 'is_relative': is_relative, 'sha256_stream': sha256_stream}
    exec(compile(source, str(path), 'exec'), namespace)
    return namespace


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--package', type=Path, default=DEFAULT_PACKAGE)
    parser.add_argument('--out', type=Path, default=DEFAULT_OUT)
    parser.add_argument('--accel', choices=('kvm', 'tcg'), default='kvm')
    parser.add_argument('--gic-version', choices=('host', '2', '3'))
    parser.add_argument('--fast-2d', action='store_true')
    parser.add_argument('--check-only', action='store_true', help='verify package and launch a paused accelerator probe')
    parser.add_argument('--live', action='store_true', help='stream progress and benchmark logs to standard output')
    parser.add_argument('--video-assets', type=Path, help='run a separate playback/scanout diagnostic with probe.html and motion.webm')
    args = parser.parse_args()
    if args.check_only and args.video_assets:
        parser.error('--video-assets requires a full diagnostic run')
    if not sys.platform.startswith('linux'):
        raise ValueError('Use the Linux CLI on a Linux host')
    if args.live:
        live_progress('preflight')
    qemu = shutil.which('qemu-system-aarch64')
    if qemu is None:
        raise ValueError('qemu-system-aarch64 is missing from PATH')
    if args.accel == 'tcg' and args.gic_version == 'host':
        raise ValueError('Host GIC selection requires KVM')
    gic = args.gic_version or ('host' if args.accel == 'kvm' else None)
    machine = f'virt,gic-version={gic}' if gic else 'virt'
    cpu = 'host' if args.accel == 'kvm' else 'cortex-a72'
    probe = verified_platform(qemu, args.accel, cpu, machine)
    package = args.package.resolve()
    verifier = package_verifier(package)
    manifest = verifier['read_json'](package / 'manifest.json')
    if args.fast_2d and 'fast-2d' not in manifest.get('launch_modes', []):
        raise ValueError('The designated T23 package does not expose Fast2D')
    identity = verifier['check_assets'](package, verifier['PROFILES']['t23'])
    runner = package / 'run_staging_vm.py'
    if not any(item['path'] == runner.name for item in manifest['runtime']):
        raise ValueError('The package manifest does not identify the runner')
    qemu_version = subprocess.check_output([qemu, '--version'], text=True).splitlines()[0]
    preflight = dict(accel=args.accel, cpu=cpu, machine=machine, qemu_path=qemu, qemu_version=qemu_version,
                     host=platform.platform(), host_arch=platform.machine(), assets=identity, probe=probe)
    if args.check_only:
        print(json.dumps(preflight, indent=2))
        return 0
    __import__('PIL.Image')
    out = verifier['check_output_directory'](args.out, package)
    mode = 'fast-2d' if args.fast_2d else 'standard'
    run_id = datetime.now(timezone.utc).strftime(f't23-{args.accel}-{mode}-%Y%m%dT%H%M%SZ-') + uuid4().hex[:8]
    run = out / run_id
    run.mkdir(parents=True)
    write_json(run / 'preflight.json', preflight)
    if args.live:
        print('XK_RUN_DIR ' + json.dumps(str(run)), flush=True)
        live_progress('boot')
    source = adapt_runner(runner.read_text(encoding='utf-8'), qemu, args.accel, cpu, machine, args.live)
    if args.video_assets:
        tests_dir = ROOT / 'tests'
        if not (tests_dir / 't23_video_scanout.py').is_file():
            raise ValueError('--video-assets requires the repository tests/ directory; use the repository-root entry')
        sys.path.insert(0, str(tests_dir))
        from t23_video_scanout import add_video_trial
        source = add_video_trial(source, args.video_assets.resolve(), replace_once)
    (run / 'effective-runner.py').write_text(source, encoding='utf-8')
    with tempfile.TemporaryDirectory(prefix='xk-t23-') as tmp:
        stage = Path(tmp)
        for item in ('kernel', 'disk.img', 'pages', 'build', 'host', 'guest'):
            (stage / item).symlink_to(package / item)
        script = stage / 'run_staging_vm.py'
        script.write_text(source, encoding='utf-8')
        command = [sys.executable, '-B']
        if args.live:
            command.append('-u')
        command += [str(script), str(run), run_id, 'preload', 'file', 'probe']
        if args.fast_2d:
            command.append('--fast-2d')
        with (run / 'runner.log').open('xb') as log:
            if args.live:
                with subprocess.Popen(command, cwd=stage, stdout=subprocess.PIPE,
                                      stderr=subprocess.STDOUT) as process:
                    for line in process.stdout:
                        log.write(line)
                        log.flush()
                        print(line.decode('utf-8', errors='replace'), end='', flush=True)
                    rc = process.wait()
            else:
                rc = subprocess.run(command, cwd=stage, stdout=log, stderr=subprocess.STDOUT).returncode
    if args.live:
        live_progress('verify')
    session = run / 'measure/probes' / run_id
    try:
        result = verifier['evaluate'](session, run_id, rc, identity, False)
        result['observed_launch_mode'] = verifier['read_json'](session / 'sample.json')['environment']['launch_mode']
        result['checks']['accelerator'] = result['shutdown']['accelerator_verified'] is True
        result['checks']['launch_mode'] = result['observed_launch_mode'] == mode
    except (OSError, ValueError, KeyError) as error:
        result = dict(run_id=run_id, runner_rc=rc, checks={'runner_evidence': False}, evidence_error=str(error))
    if args.video_assets:
        video_report = session / 'video.json'
        result['video_scanout'] = verifier['read_json'](video_report).get('result') if video_report.is_file() else None
        result['checks']['video_scanout'] = result['video_scanout'] is not None
    result['asset_sha256'] = verifier['check_assets'](package, verifier['PROFILES']['t23'])
    result['checks']['assets_after'] = result['asset_sha256'] == identity
    result['verdict'] = 'PASS' if all(result['checks'].values()) else 'FAIL'
    write_json(run / 'acceptance.json', result)
    print(f'{result["verdict"]} {run / "acceptance.json"}')
    return 0 if result['verdict'] == 'PASS' else 1


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (OSError, ImportError, RuntimeError, ValueError, KeyError, subprocess.SubprocessError) as error:
        print(f'Linux preflight or runtime failed: {error}', file=sys.stderr)
        sys.exit(2)

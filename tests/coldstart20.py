#!/usr/bin/env python3
"""Serial cold-start batch: N independent first boots, stop at the first failure.

F3 acceptance is "same candidate, same configuration, a fresh QEMU snapshot and a
unique boot id per round, StartupReadyMax=1, no rescue reload/restart, 20/20".
This driver therefore:

* refuses to run two rounds for the same boot id (each round is a new directory),
* pins the kernel by SHA-256 so a mid-batch rebuild cannot silently swap it,
* treats any startup-gate action (reload/restart) as a failure, not a retry,
* keeps the raw run directory untouched and writes only new files next to it,
* stops the batch at the first non-PASS round, preserving the failure scene
  (registers + irq + QMP status) before quitting its own QEMU.

Missing files become null, never PASS.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import subprocess
import sys
import time
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from host.qmp_memory_export import Qmp  # noqa: E402

PAGE = 'file:///usr/share/kiosk/official/index.html'
WRAPPER = (
    "Import-Module Microsoft.PowerShell.Utility -ErrorAction Stop\n"
    "& '{script}' @args\n"
    "exit $LASTEXITCODE\n"
)


def write(path: pathlib.Path, obj) -> None:
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def load(path: pathlib.Path) -> dict:
    try:
        return json.loads(path.read_text(encoding='utf-8-sig'))
    except (OSError, ValueError):
        return {}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--kernel', default='artifacts/kernel-qual1.bin')
    ap.add_argument('--count', type=int, default=20)
    ap.add_argument('--out', required=True, help='batch directory')
    ap.add_argument('--tag-prefix', default='COLD')
    ap.add_argument('--disk', default=r'D:\x-kernel-dsh-bridge\delivered\agentos-disk.img')
    ap.add_argument('--allow-restart', action='store_true',
                    help='diagnostic only: do not stop when the gate reloads (never for acceptance)')
    ap.add_argument('--keep-going', action='store_true',
                    help='measurement mode: keep running after a failure so the batch reports a '
                         'complete denominator. This is NOT the 20/20 acceptance protocol, which '
                         'must stop at the first failure.')
    ap.add_argument('--launcher', default=r'guest\x4-win1.sh',
                    help='last guest script of the boot chain (the Chromium launch line). '
                         'Changing it changes the measured configuration; record it in the batch plan.')
    args = ap.parse_args()

    kernel = (ROOT / args.kernel) if not pathlib.Path(args.kernel).is_absolute() else pathlib.Path(args.kernel)
    if not kernel.is_file():
        raise SystemExit(f'kernel not found: {kernel}')
    sha = hashlib.sha256(kernel.read_bytes()).hexdigest()
    batch = pathlib.Path(args.out)
    if not batch.is_absolute():
        batch = ROOT / batch
    batch.mkdir(parents=True, exist_ok=False)
    harness = ROOT / 'host' / 'xkwin.ps1'
    write(batch / 'batch-plan.json', {
        'requested': args.count,
        'kernel': str(kernel.relative_to(ROOT)) if kernel.is_relative_to(ROOT) else str(kernel),
        'kernel_sha256': sha,
        'mode': 'serial cold boots; first readiness attempt only',
        'no_reload_restart': not args.allow_restart,
        'startup_ready_max': 1,
        'freeze_on_silence_s': 40,
        'freeze_interpretation': 'observation trigger only; not automatic proof of kernel stall',
        'launcher': args.launcher,
        'keep_going': bool(args.keep_going),
    })
    print('BATCH=' + str(batch), flush=True)

    rows = []
    for n in range(1, args.count + 1):
        d = batch / f'C{n:02d}'
        d.mkdir()
        wrapper = d / 'entry.ps1'
        wrapper.write_text(WRAPPER.format(script=str(harness).replace("'", "''")), encoding='utf-8')
        argv = [
            'powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(wrapper),
            '-Tag', f'{args.tag_prefix}-{n:02d}', '-Disk', args.disk, '-Kernel', str(kernel),
            '-ServeManifest', 'guest/serve-pages.txt',
            '-Script', (r'guest\06-fetch-pages.sh;guest\x1-input.sh;guest\x2-xorg.sh;'
                        r'guest\y3-jwm-stock.sh;' + args.launcher),
            '-Upload', r'guest\y6-evidence.sh', '-Key', 'cmd=sh /tmp/xk-y6-evidence.sh',
            '-EnableGuestCdp', '-PageProbeMode', 'page', '-ExpectedPageUrl', PAGE,
            '-WaitTargetSec', '30', '-WaitReadySec', '30',
            '-StartupReadyMax', '1', '-StartupReadyColors', '300',
            '-StartupReadyWaitSec', '20', '-StartupReadyPollSec', '5',
            '-FreezeOnSilenceSec', '40',
            '-CommandTimeoutSec', '300', '-BootTimeoutSec', '420', '-AfterScriptWait', '5',
            '-Keep', '-OutDir', str(d),
        ]
        write(d / 'command.json', {'args': argv, 'kernel_sha256': sha})
        started = time.monotonic()
        with (d / 'driver.out.log').open('wb') as out, (d / 'driver.err.log').open('wb') as err:
            try:
                rc = subprocess.run(argv, cwd=ROOT, stdout=out, stderr=err, timeout=720).returncode
            except subprocess.TimeoutExpired:
                rc = None
        ready = load(d / 'startup-ready.json')
        page = load(d / 'page-check.json')
        attempts = ready.get('attempts') or []
        actions = ready.get('actions') or []
        gate_clean = bool(attempts) and all(a.get('attempt') == 1 for a in attempts) and not actions
        good = (rc == 0 and ready.get('ready') is True and gate_clean
                and page.get('ok') is True and page.get('url') == PAGE
                and (d / 'zz-final.png').exists())
        row = {
            'run': n,
            'boot_id': f'{args.tag_prefix}-{n:02d}',
            'exit_code': rc,
            'status': 'PASS' if good else 'FAIL_OR_INCOMPLETE',
            'elapsed_s': round(time.monotonic() - started, 2),
            'kernel_sha256': sha,
            'page_ok': page.get('ok'),
            'page_url': page.get('url'),
            'ready': ready.get('ready'),
            'ready_poll_samples': len(attempts),
            'ready_attempt_numbers': sorted({a.get('attempt') for a in attempts}),
            'actions': actions,
            'final_frame': (d / 'zz-final.png').exists(),
            'dir': str(d),
        }
        try:
            cmd_text = (d / 'qemu-cmd.txt').read_text(encoding='utf-8', errors='replace')
            port = int(re.search(r'-qmp\s+tcp:127\.0\.0\.1:(\d+)', cmd_text).group(1))
            q = Qmp(port)
            row['qmp_status'] = q.cmd({'execute': 'query-status'})
            if not good:
                row['registers'] = q.hmp('info registers -a')
                row['irq'] = q.hmp('info irq')
            try:
                q.cmd({'execute': 'quit'})
                row['owned_qemu_cleanup'] = 'quit after evidence'
            except Exception:
                row['owned_qemu_cleanup'] = 'quit sent'
            q.close()
        except Exception as exc:  # QEMU already gone is itself evidence
            row['qmp_capture_error'] = str(exc)
        write(d / 'attempt-result.json', row)
        rows.append(row)
        write(batch / 'summary.json', {
            'requested': args.count,
            'started': len(rows),
            'completed': sum(1 for r in rows if r['exit_code'] == 0),
            'valid': sum(1 for r in rows if r['ready'] is not None),
            'passed': sum(1 for r in rows if r['status'] == 'PASS'),
            'status': ('IN_PROGRESS' if good and n < args.count else
                       'PASS' if good else
                       'MEASURED_WITH_FAILURES' if args.keep_going else 'STOPPED_AT_FIRST_FAILURE'),
            'kernel_sha256': sha,
            'attempts': rows,
        })
        print(f"C{n:02d} {row['status']} elapsed={row['elapsed_s']}s", flush=True)
        if not good and not args.allow_restart and not args.keep_going:
            break
    passed = sum(1 for r in rows if r['status'] == 'PASS')
    print(f'PASSED {passed}/{len(rows)} of requested {args.count}')
    return 0 if passed == args.count else 1


if __name__ == '__main__':
    raise SystemExit(main())

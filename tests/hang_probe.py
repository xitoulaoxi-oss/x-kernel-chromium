#!/usr/bin/env python3
"""Prove a stopped renderer really stops serving the page, and that CONT restores it.

Why this exists: `guest/fault-renderer.sh stop` delivers SIGSTOP (rc=0) but this
kernel stops answering /proc for the stopped task, so the state letter and even
`kill -0` cannot confirm the freeze from inside the guest.  The page is the other
observable: with the renderer stopped, the browser's DevTools target stops
answering within the probe budget; after SIGCONT it answers again.

The harness is driven with a long `wait=` between the stop and the cont so this
driver can run the probe *during* the stopped window.

Usage: python tests/hang_probe.py --out <dir> [--kernel ...]
Exit 0 only when (frozen probe fails) and (resumed probe passes).
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
PAGE = 'file:///usr/share/kiosk/official/index.html'
SCRIPTS = (r'guest\06-fetch-pages.sh;guest\x1-input.sh;guest\x2-xorg.sh;'
           r'guest\y3-jwm-stock.sh;guest\x4-win1.sh')
KEYS = ('cmd=sh /tmp/xk-fault-renderer.sh stopall@2;'
        'wait=50;'
        'cmd=sh /tmp/xk-fault-renderer.sh contall@4;'
        'cmd=sh /tmp/xk-fault-status.sh@2')


def probe(endpoint: str, out: pathlib.Path) -> dict:
    started = time.monotonic()
    rc = subprocess.run([sys.executable, str(ROOT / 'host' / 'page_probe.py'),
                         '--endpoint', endpoint, '--expected-url', PAGE, '--mode', 'page',
                         '--wait-target-sec', '8', '--wait-ready-sec', '5',
                         '--out', str(out)],
                        cwd=ROOT, capture_output=True, text=True, timeout=120).returncode
    doc = {'rc': rc, 'elapsed_s': round(time.monotonic() - started, 2)}
    try:
        doc.update(json.loads(out.read_text(encoding='utf-8-sig')))
    except (OSError, ValueError):
        pass
    return doc


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--kernel', default='artifacts/kernel-qual1.bin')
    ap.add_argument('--disk', default=r'D:\x-kernel-dsh-bridge\delivered\agentos-disk.img')
    ap.add_argument('--out', required=True)
    args = ap.parse_args()

    out = pathlib.Path(args.out)
    if not out.is_absolute():
        out = ROOT / out
    out.mkdir(parents=True, exist_ok=True)
    argv = ['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass',
            '-File', str(ROOT / 'host' / 'xkwin.ps1'),
            '-Tag', 'HANG-PROBE', '-Disk', args.disk, '-Kernel', args.kernel,
            '-ServeManifest', str(ROOT / 'guest' / 'serve-pages.txt'),
            '-Script', SCRIPTS,
            '-Upload', r'guest\fault-renderer.sh;guest\fault-status.sh',
            '-Key', KEYS,
            '-EnableGuestCdp', '-StartupReadyColors', '300', '-StartupReadyMax', '2',
            '-StartupReadyWaitSec', '20', '-StartupReadyPollSec', '5',
            '-CommandTimeoutSec', '300', '-BootTimeoutSec', '420', '-AfterScriptWait', '10',
            '-OutDir', str(out)]
    with (out / 'driver.out.log').open('wb') as o, (out / 'driver.err.log').open('wb') as e:
        proc = subprocess.Popen(argv, cwd=ROOT, stdout=o, stderr=e)

    console = out / 'console.log'
    endpoint_file = out / 'cdp-endpoint.txt'
    result = {'schema': 'xk-hang-probe/1', 'dir': str(out)}

    def wait_for(pattern: str, timeout: float) -> bool:
        end = time.time() + timeout
        while time.time() < end:
            if console.exists():
                try:
                    if re.search(pattern, console.read_text(encoding='utf-8', errors='replace')):
                        return True
                except OSError:
                    pass
            if proc.poll() is not None and not console.exists():
                return False
            time.sleep(1)
        return False

    try:
        if not wait_for(r'FAULT_STOPALL', 300):
            result['error'] = 'stop marker never appeared'
            return 2
        result['stop_seen_at'] = time.strftime('%H:%M:%S')
        # The endpoint file is written before the scripts run.
        endpoint = endpoint_file.read_text(encoding='utf-8').strip() if endpoint_file.exists() else ''
        result['endpoint'] = endpoint
        if endpoint:
            frozen = probe(endpoint, out / 'probe-frozen.json')
            result['probe_frozen'] = frozen
        if not wait_for(r'FAULT_CONTALL', 240):
            result['error'] = 'cont marker never appeared'
            return 2
        result['cont_seen_at'] = time.strftime('%H:%M:%S')
        # The frozen probe's timeout leaves the browser's single DevTools
        # connection half-closed; a fresh connection can be refused for a few
        # seconds.  Retry rather than recording the transport hiccup as a
        # failure to resume.
        if endpoint:
            for attempt in range(1, 5):
                time.sleep(5 if attempt > 1 else 3)
                resumed = probe(endpoint, out / 'probe-resumed.json')
                resumed['attempt'] = attempt
                if resumed.get('ok'):
                    break
            result['probe_resumed'] = resumed
    finally:
        try:
            proc.wait(timeout=600)
        except subprocess.TimeoutExpired:
            proc.kill()

    frozen_ok = not (result.get('probe_frozen') or {}).get('ok')
    resumed_ok = bool((result.get('probe_resumed') or {}).get('ok'))
    result['frozen_page_unresponsive'] = frozen_ok
    result['resumed_page_responsive'] = resumed_ok
    result['pass'] = bool(frozen_ok and resumed_ok)
    (out / 'hang-probe.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n',
                                         encoding='utf-8')
    print(json.dumps({k: result.get(k) for k in
                      ('frozen_page_unresponsive', 'resumed_page_responsive', 'pass',
                       'probe_frozen', 'probe_resumed')}, ensure_ascii=False)[:900])
    return 0 if result['pass'] else 1


if __name__ == '__main__':
    sys.exit(main())

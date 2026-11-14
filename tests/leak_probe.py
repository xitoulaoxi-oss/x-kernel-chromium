#!/usr/bin/env python3
"""Chromium-attributed memory probe: allocate, hold, release, and watch the heap.

Why this exists: this kernel's procfs exposes no per-process RSS for Chromium
(`statm`, `stat` rss and `VmRSS` are all unavailable), so the leak class cannot be
judged from the guest.  Chromium's own V8 heap counter is the other attribution:
it is produced by the browser, not inferred from the host or from guest-wide
memory, so a deliberate allocation that is retained and then released must move
`JSHeapUsedSize` up and back down.

This is a *tool capability* probe (does the observation channel see the growth and
the release), not a claim that Chromium leaks.

Usage: python tests/leak_probe.py --out <dir> [--kernel ...]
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
sys.path.insert(0, str(ROOT))
from host.page_probe import WebSocket, http_json  # noqa: E402
from host.qmp_memory_export import Qmp  # noqa: E402

PAGE = 'file:///usr/share/kiosk/official/index.html'
ALLOC = ("window.__leak = []; for (var i = 0; i < 40; i++) "
         "window.__leak.push(new Array(1000000).fill(i)); 'allocated ' + window.__leak.length")
RELEASE = "window.__leak = null; 'released'"


def cdp(ws, msg_id, method, params=None):
    ws.send(json.dumps({'id': msg_id, 'method': method, 'params': params or {}}).encode())
    while True:
        reply = ws.receive()
        if reply.get('id') == msg_id:
            if 'error' in reply:
                raise RuntimeError(f'{method}: {reply["error"]}')
            return reply.get('result', {})


def heap_mb(ws, msg_id):
    metrics = cdp(ws, msg_id, 'Performance.getMetrics').get('metrics', [])
    for m in metrics:
        if m.get('name') == 'JSHeapUsedSize':
            return round(m.get('value', 0) / (1024 * 1024), 2)
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--kernel', default='artifacts/kernel-qual1.bin')
    ap.add_argument('--disk', default=r'D:\x-kernel-dsh-bridge\delivered\agentos-disk.img')
    ap.add_argument('--out', required=True)
    ap.add_argument('--launcher', default=r'guest\x4-win1-ipgpu.sh',
                    help='last guest script of the boot chain; T22 acceptance uses '
                         r'guest\x4-win1-gpuoff.sh. Default kept for backward compatibility.')
    args = ap.parse_args()

    out = pathlib.Path(args.out)
    if not out.is_absolute():
        out = ROOT / out
    out.mkdir(parents=True, exist_ok=True)
    argv = ['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass',
            '-File', str(ROOT / 'host' / 'xkwin.ps1'),
            '-Tag', 'LEAK-PROBE', '-Disk', args.disk, '-Kernel', args.kernel,
            '-ServeManifest', str(ROOT / 'guest' / 'serve-pages.txt'),
            '-Script', (r'guest\06-fetch-pages.sh;guest\x1-input.sh;guest\x2-xorg.sh;'
                        r'guest\y3-jwm-stock.sh;' + args.launcher),
            '-EnableGuestCdp', '-StartupReadyColors', '300', '-StartupReadyMax', '2',
            '-StartupReadyWaitSec', '20', '-StartupReadyPollSec', '5',
            '-CommandTimeoutSec', '300', '-BootTimeoutSec', '420', '-AfterScriptWait', '120',
            '-Keep', '-NoShutdown', '-OutDir', str(out)]
    with (out / 'driver.out.log').open('wb') as o, (out / 'driver.err.log').open('wb') as e:
        proc = subprocess.Popen(argv, cwd=ROOT, stdout=o, stderr=e)

    console, endpoint_file = out / 'console.log', out / 'cdp-endpoint.txt'
    result = {'schema': 'xk-leak-probe/1', 'dir': str(out)}
    try:
        end = time.time() + 300
        while time.time() < end:
            if console.exists() and re.search(r'wins=[1-9]',
                                              console.read_text(encoding='utf-8', errors='replace')):
                break
            time.sleep(2)
        endpoint = endpoint_file.read_text(encoding='utf-8').strip() if endpoint_file.exists() else ''
        result['endpoint'] = endpoint
        if not endpoint:
            result['error'] = 'no CDP endpoint'
            return 2
        listing, _ = http_json(endpoint, '/json/list', 10)
        targets = [t for t in listing if isinstance(t, dict) and t.get('type') == 'page']
        target = next((t for t in targets if t.get('url') == PAGE), targets[0] if targets else None)
        if not target:
            result['error'] = 'no page target'
            return 2
        result['target_url'] = target.get('url')
        ws = WebSocket(endpoint, '/devtools/page/' + target['id'], 20)
        try:
            cdp(ws, 1, 'Performance.enable')
            before = heap_mb(ws, 2)
            started = time.monotonic()
            alloc = cdp(ws, 3, 'Runtime.evaluate', {'expression': ALLOC, 'returnByValue': True})
            time.sleep(5)
            held = heap_mb(ws, 4)
            rel = cdp(ws, 5, 'Runtime.evaluate', {'expression': RELEASE, 'returnByValue': True})
            time.sleep(5)
            cdp(ws, 6, 'HeapProfiler.collectGarbage')
            time.sleep(2)
            after = heap_mb(ws, 7)
            result.update({
                'heap_mb_before': before, 'heap_mb_held': held, 'heap_mb_after_release': after,
                'alloc_result': (alloc.get('result') or {}).get('value'),
                'release_result': (rel.get('result') or {}).get('value'),
                'elapsed_s': round(time.monotonic() - started, 1),
            })
            result['grew_on_alloc'] = bool(before is not None and held is not None and held > before + 5)
            result['fell_after_release'] = bool(held is not None and after is not None and after < held - 5)
            result['pass'] = bool(result['grew_on_alloc'] and result['fell_after_release'])
        finally:
            ws.close()
    finally:
        result['console_tail'] = ''
        try:
            text = console.read_text(encoding='utf-8', errors='replace')
            result['console_tail'] = re.sub(r'\x1b\[[0-9;?]*[a-zA-Z]', '', text)[-800:]
        except OSError:
            pass
        (out / 'leak-probe.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n',
                                             encoding='utf-8')
        try:
            text = (out / 'qemu-cmd.txt').read_text(encoding='utf-8', errors='replace')
            port = int(re.search(r'-qmp\s+tcp:127\.0\.0\.1:(\d+)', text).group(1))
            q = Qmp(port)
            q.cmd({'execute': 'quit'})
            q.close()
        except Exception:
            pass
        try:
            proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            proc.kill()

    print(json.dumps({k: result.get(k) for k in
                      ('heap_mb_before', 'heap_mb_held', 'heap_mb_after_release',
                       'grew_on_alloc', 'fell_after_release', 'pass', 'error')},
                     ensure_ascii=False))
    return 0 if result.get('pass') else 1


if __name__ == '__main__':
    sys.exit(main())

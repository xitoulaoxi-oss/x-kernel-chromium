#!/usr/bin/env python3
"""Single-arm smoke gate: evaluate the layered stages of one smoke session."""
import argparse
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def load(p):
    try:
        return json.loads(p.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--session', required=True)
    ap.add_argument('--arm', default='before')
    ap.add_argument('--out', required=True)
    args = ap.parse_args()
    d = pathlib.Path(args.session)
    if not d.is_absolute():
        d = ROOT / d
    run = load(d / 'smoke-run.json') or {}
    err = (d / 'harness-error.txt')
    page = load(d / 'page-check.json') or {}
    frame = load(d / 'frame-watch.json') or {}
    analysis = frame.get('analysis') or {}
    roles = load(d / 'browser-processes.json') or {}
    text = ANSI.sub('', (d / 'console.log').read_text(encoding='utf-8', errors='replace')) if (d / 'console.log').is_file() else ''
    t0 = re.search(r'NET_T0 ([\d.]+)', text)
    marker = re.search(r'launch_marker_pid=(\d+) marker22=(\d+)', text)
    dump = re.search(r'renderer_pid_dump=(\d+) renderer22=(\d+)', text)
    procs = {int(m.group(1)): {'start': int(m.group(3)), 'type': m.group(4)}
             for m in re.finditer(r'PROC pid=(\d+) ppid=(\d+) start=(\d+) type=(\w+)', text)}
    renderers = [int(x) for x in (roles.get('renderer_pids') or []) if isinstance(x, int)]
    marker22 = int(marker.group(2)) if marker else None
    monitor = int(dump.group(1)) if dump else None
    role_pid = None
    if monitor in renderers and procs.get(monitor):
        role_pid = monitor
    else:
        cands = [(p, procs[p]['start']) for p in renderers if p in procs and marker22 and procs[p]['start'] >= marker22]
        if cands:
            role_pid = min(cands, key=lambda x: x[1])[0]
    net_ms = None
    if t0 and isinstance(page.get('page_load_end_ms'), (int, float)):
        net_ms = round(page['page_load_end_ms'] - float(t0.group(1)) * 1000.0, 1)
    stages = {
        'boot_and_scripts': {'harness_exit': run.get('harness_exit'),
                             'harness_error': err.read_text(encoding='utf-8', errors='replace').strip()[:200] if err.is_file() else None},
        'launch': {'marker22': marker22, 'monitor_renderer': monitor},
        'frame': {'found': analysis.get('found'), 'first_frame_s': analysis.get('first_frame_s'),
                  'bracket_s': analysis.get('first_frame_bracket_s')},
        'cdp_target': {'target_status': page.get('target_status'), 'target_id': page.get('target_id')},
        'page': {'ok': page.get('ok'), 'url': page.get('url'), 'ready_state': page.get('ready_state'),
                 'error': page.get('error')},
        'role': {'systeminfo_renderers': renderers, 'selected_renderer': role_pid,
                 'selected_proc_type': procs.get(role_pid, {}).get('type') if role_pid else None,
                 'role_verified': role_pid is not None},
        'timing': {'t0': float(t0.group(1)) if t0 else None, 'net_ms': net_ms},
    }
    reasons = []
    if run.get('harness_exit') != 0:
        reasons.append('harness exit ' + str(run.get('harness_exit')))
    if page.get('ok') is not True or page.get('url') != 'file:///usr/share/kiosk/official/index.html':
        reasons.append('page check failed')
    if analysis.get('found') is not True:
        reasons.append('no content frame')
    if role_pid is None:
        reasons.append('renderer role not joined')
    if net_ms is None or net_ms <= 0:
        reasons.append('no net time')
    doc = {'schema': 'xk-smoke-gate/1', 'arm': args.arm, 'session': str(d.relative_to(ROOT)),
           'stages': stages, 'reasons': reasons, 'release': not reasons,
           'next_action': ('run the same arm with the whole-guest sampler' if not reasons
                           else 'keep this failure, then one known-page control run; change one variable')}
    out = pathlib.Path(args.out)
    if not out.is_absolute():
        out = ROOT / out
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'release': doc['release'], 'reasons': reasons, 'net_ms': net_ms,
                      'role_pid': role_pid, 'frame': analysis.get('found')}, indent=1))
    return 0 if doc['release'] else 1


if __name__ == '__main__':
    sys.exit(main())

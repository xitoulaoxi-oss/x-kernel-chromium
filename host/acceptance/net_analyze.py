#!/usr/bin/env python3
"""Analyse the combined net-optimization / page-load / renderer-role sessions.

For every session directory net-<arm>-<i>:
  * t0 and the end of the arm step come from the guest console;
  * page-load timestamps come from the CDP page probe (browser epoch, ms);
  * the renderer role comes from Chromium SystemInfo.getProcessInfo, joined to
    the guest /proc snapshot by PID and creation tick (stat field 22);
  * the first-frame bracket comes from the frame watch.
Net time is measured from the common t0 (before the arm step) to
timeOrigin+loadEventEnd, so it includes the whole step, launch and load.
"""
import argparse
import json
import pathlib
import re
import statistics
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
INDEX = 'file:///usr/share/kiosk/official/index.html'
ANSI = re.compile(r'\x1b\[[0-9;]*[A-Za-z]')


def load(p):
    try:
        return json.loads(p.read_text(encoding='utf-8-sig'))
    except (OSError, ValueError):
        return None


def numbers(vals):
    vals = [v for v in vals if isinstance(v, (int, float))]
    if not vals:
        return None
    return {'n': len(vals), 'median': round(statistics.median(vals), 1),
            'min': round(min(vals), 1), 'max': round(max(vals), 1)}


def one(d):
    text = ANSI.sub('', (d / 'console.log').read_text(encoding='utf-8', errors='replace')) if (d / 'console.log').is_file() else ''
    t0 = re.search(r'NET_T0 ([\d.]+) ARM=(\w+)', text)
    step = re.search(r'NET_STEP_DONE ([\d.]+) ARM=(\w+)', text)
    marker = re.search(r'launch_marker_pid=(\d+) marker22=(\d+)', text)
    dump = re.search(r'renderer_pid_dump=(\d+) renderer22=(\d+)', text)
    delta = re.search(r'delta_ticks=(-?\d+)', text)
    procs = {}
    for m in re.finditer(r'PROC pid=(\d+) ppid=(\d+) start=(\d+) type=(\w+)', text):
        procs[int(m.group(1))] = {'ppid': int(m.group(2)), 'start': int(m.group(3)), 'type': m.group(4)}
    page = load(d / 'page-check.json') or {}
    roles = load(d / 'browser-processes.json') or {}
    frame = load(d / 'frame-watch.json') or {}
    analysis = frame.get('analysis') or {}
    renderer_pids = [int(x) for x in (roles.get('renderer_pids') or []) if isinstance(x, int)]
    monitor_pid = int(dump.group(1)) if dump else None
    monitor_start = int(dump.group(2)) if dump else None
    # The role source is Chromium SystemInfo; the monitor's zygote-child guess
    # is only a candidate (it picked a storage service in the first session).
    # Join by PID to the guest snapshot and use the earliest SystemInfo renderer
    # created at or after the launch marker; the cmdline --type is recorded but
    # not authoritative (it disagreed with SystemInfo for two renderers).
    role_pid = None
    role_start = None
    marker22 = int(marker.group(2)) if marker else None
    if monitor_pid and monitor_pid in renderer_pids and procs.get(monitor_pid) and marker22 is not None             and procs[monitor_pid]['start'] >= marker22:
        role_pid, role_start = monitor_pid, procs[monitor_pid]['start']
    else:
        cands = [(pid, procs[pid]['start']) for pid in renderer_pids
                 if pid in procs and marker22 is not None and procs[pid]['start'] >= marker22]
        if cands:
            role_pid, role_start = min(cands, key=lambda x: x[1])
    role_ok = role_pid is not None
    creation_s = round((role_start - marker22) / 100.0, 2) if role_ok and marker22 is not None else None
    t0_s = float(t0.group(1)) if t0 else None
    step_s = float(step.group(1)) if step else None
    t_origin = page.get('time_origin')
    load_end = page.get('page_load_end_ms')
    net_ms = None
    # page_load_end_ms is an absolute epoch timestamp (verified against the
    # evidence files), not a duration: net = loadEnd_epoch - t0_epoch.
    if t0_s is not None and isinstance(load_end, (int, float)) and isinstance(t_origin, (int, float)) and load_end > t_origin:
        net_ms = round(load_end - t0_s * 1000.0, 1)
    page_ms = round(load_end - t_origin, 1) if isinstance(t_origin, (int, float)) and isinstance(load_end, (int, float)) and load_end > t_origin else None
    valid = bool(page.get('ok') is True and page.get('ready_state') == 'complete'
                 and page.get('url') == INDEX and net_ms and net_ms > 0
                 and analysis.get('found') is True and creation_s is not None
                 and (analysis.get('first_frame_s') or 0) > 0)
    reasons = []
    if page.get('ok') is not True:
        reasons.append('page probe failed: ' + str(page.get('error')))
    if page.get('ready_state') != 'complete':
        reasons.append('ready_state ' + str(page.get('ready_state')))
    if page.get('url') != INDEX:
        reasons.append('url ' + str(page.get('url')))
    if not net_ms:
        reasons.append('no net time (t0 or load end missing)')
    if analysis.get('found') is not True:
        reasons.append('no first frame')
    if creation_s is None:
        reasons.append('renderer role/creation not verified')
    return {
        'session': d.name, 'arm': t0.group(2) if t0 else None,
        't0': t0_s, 'step_done': step_s, 'step_s': round(step_s - t0_s, 2) if t0_s and step_s else None,
        'net_ms': net_ms, 'page_load_ms': page_ms,
        'page_ok': page.get('ok') is True, 'ready_state': page.get('ready_state'),
        'url': page.get('url'), 'navigation_id': page.get('navigation_id'),
        'first_frame_s': analysis.get('first_frame_s'),
        'first_frame_bracket_s': analysis.get('first_frame_bracket_s'),
        'marker22': marker22,
        'renderer_pid_monitor': monitor_pid, 'renderer22': monitor_start,
        'renderer_pids_systeminfo': renderer_pids,
        'renderer_role_pid': role_pid, 'renderer_role_start': role_start,
        'renderer_proc_type': procs.get(role_pid, {}).get('type') if role_pid else None,
        'renderer_role_verified': role_ok,
        'renderer_fallback': (role_pid, role_start) if role_ok and role_pid != monitor_pid else None,
        'creation_s': creation_s,
        'valid': valid, 'reasons': reasons,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', required=True)
    ap.add_argument('--arms', default='before,control,preload')
    ap.add_argument('--out', required=True)
    args = ap.parse_args()
    base = pathlib.Path(args.base)
    if not base.is_absolute():
        base = ROOT / base
    result = {'schema': 'xk-net-optimization/1', 'arms': {}, 'generated_unix': None}
    for arm in args.arms.split(','):
        dirs = sorted(p for p in base.glob('net-' + arm + '-*') if p.is_dir())
        rows = [one(d) for d in dirs]
        valid = [r for r in rows if r['valid']]
        result['arms'][arm] = {
            'sessions': len(rows), 'valid': len(valid),
            'net_ms': numbers([r['net_ms'] for r in valid]),
            'page_load_ms': numbers([r['page_load_ms'] for r in valid]),
            'first_frame_s': numbers([r['first_frame_s'] for r in valid]),
            'creation_s': numbers([r['creation_s'] for r in valid]),
            'step_s': numbers([r['step_s'] for r in valid]),
            'rows': rows,
        }
        print(arm, 'sessions', len(rows), 'valid', len(valid),
              'net', result['arms'][arm]['net_ms'], 'page', result['arms'][arm]['page_load_ms'],
              'first', result['arms'][arm]['first_frame_s'], 'creation', result['arms'][arm]['creation_s'])
        for r in rows:
            if not r['valid']:
                print('  invalid', r['session'], r['reasons'])
    out = pathlib.Path(args.out)
    if not out.is_absolute():
        out = ROOT / out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('wrote', out)
    return 0


if __name__ == '__main__':
    sys.exit(main())

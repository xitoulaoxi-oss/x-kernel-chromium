#!/usr/bin/env python3
"""Validate one session's recorded renderer creation timing, without guessing identity."""
from __future__ import annotations

import argparse
import json
import pathlib
import re


def read_json(path):
    try:
        value = json.loads(path.read_text(encoding='utf-8-sig'))
        return value if isinstance(value, dict) else None
    except (OSError, ValueError):
        return None


def analyze(session: pathlib.Path):
    result = {'session': str(session), 'valid': False, 'reasons': []}
    reasons = result['reasons']
    try:
        console = session.joinpath('console.log').read_text(encoding='utf-8', errors='replace')
    except OSError:
        result['reasons'].append('console unavailable')
        return result
    console = re.sub(r'\x1b\[[0-9;]*[A-Za-z]', '', console)
    patterns = {
        'launch_marker': r'(?m)^launch_marker_pid=(\d+)\s+marker22=(\d+)\s*$',
        'marker_dump': r'(?m)^marker_pid=(\d+)\s+marker22=(\d+)\s*$',
        'renderer': r'(?m)^renderer_pid=(\d+)\s*$',
        'renderer_dump': r'(?m)^renderer_pid_dump=(\d+)\s+renderer22=(\d+)\s*$',
    }
    matches = {k: re.search(v, console) for k, v in patterns.items()}
    if not all(matches.values()):
        reasons.append('missing marker or renderer timestamp')
    else:
        marker, start = map(int, matches['launch_marker'].groups())
        marker2, start2 = map(int, matches['marker_dump'].groups())
        pid = int(matches['renderer'].group(1))
        pid2, end = map(int, matches['renderer_dump'].groups())
        result.update(marker_pid=marker, marker_ticks=start, renderer_pid=pid,
                      renderer_ticks=end, delta_ticks=end - start)
        if marker != marker2 or start != start2:
            reasons.append('marker identity or timestamp mismatch')
        if pid != pid2:
            reasons.append('renderer identity mismatch')
        if end <= start or end - start > 6000:
            reasons.append('timestamp delta outside expected range')
        role = read_json(session / 'browser-processes.json') or {}
        if role.get('ok') is not True or pid not in (role.get('renderer_pids') or []):
            reasons.append('renderer role not independently verified in this session')
        observed = read_json(session / 'renderer-identity.json') or {}
        if (observed.get('pid') != pid or observed.get('start_ticks') != end or
                not observed.get('boot_id') or not observed.get('ancestry_verified')):
            reasons.append('renderer lifecycle and ancestry not verified')
    frame = read_json(session / 'frame-watch.json') or {}
    if (frame.get('analysis') or {}).get('found') is not True:
        reasons.append('content frame not observed')
    final = read_json(session / 'zz-final.stats.json') or {}
    if read_json(session / 'qemu-metrics.json') is None or final.get('blank') is not False:
        reasons.append('session did not complete evidence collection')
    identity = read_json(session / 'measurement.json') or {}
    if not all(isinstance(identity.get(k), str) and identity[k].strip() for k in
               ('boot_id', 'candidate_id', 'kernel_sha256', 'launcher_sha256', 'protocol_id')):
        reasons.append('candidate and protocol provenance incomplete')
    elif any(not re.fullmatch(r'[0-9a-fA-F]{64}', identity[k])
             for k in ('kernel_sha256', 'launcher_sha256')):
        reasons.append('candidate or launcher hash invalid')
    if identity.get('harness_exit_code') != 0:
        reasons.append('successful harness exit not established')
    page = read_json(session / 'page-check.json') or {}
    if page.get('ok') is not True or not page.get('navigation_id'):
        reasons.append('completed page navigation not established')
    if matches['renderer'] and (read_json(session / 'renderer-identity.json') or {}).get('boot_id') != identity.get('boot_id'):
        reasons.append('renderer and measurement boot identities differ')
    browser = read_json(session / 'browser-identity.json') or {}
    role = read_json(session / 'browser-processes.json') or {}
    if (browser.get('boot_id') != identity.get('boot_id') or
            browser.get('pid') not in (role.get('browser_pids') or []) or
            not isinstance(browser.get('start_ticks'), int) or
            not result.get('renderer_ticks') or browser['start_ticks'] >= result['renderer_ticks']):
        reasons.append('browser creation event or identity unavailable')
    result['valid'] = not reasons
    if result['valid']:
        result['browser_start_ticks'] = browser['start_ticks']
        result['creation_seconds'] = (result['renderer_ticks'] - browser['start_ticks']) / 100.0
        result['clock'] = 'guest monotonic process starttime; 100 ticks per second'
        result['uncertainty'] = '10 ms clock resolution; process creation rather than exec dispatch'
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--run', action='append', required=True)
    parser.add_argument('--out', type=pathlib.Path, required=True)
    args = parser.parse_args()
    results = [analyze(pathlib.Path(path)) for path in args.run]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps({'schema': 'xk-creation-review/1', 'runs': results},
                                   ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'runs': len(results), 'valid': sum(r['valid'] for r in results)}))


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""Compare two bounded process snapshots from one guest boot."""
from __future__ import annotations

import argparse
import json
import pathlib
import re

ANSI = re.compile(r'\x1b\[[0-9;?]*[A-Za-z]')
STAT = re.compile(r'^STAT state=(\S+) ppid=(\d+) utime=(\d+) stime=(\d+) start=(\d+)$')


def parse_snapshots(text: str):
    snapshots, current, process = [], None, None
    for raw in ANSI.sub('', text).splitlines():
        line = raw.strip()
        match = re.fullmatch(r'STARTUP_SNAPSHOT_BEGIN epoch=(\d+)', line)
        if match:
            current = {'epoch': int(match.group(1)), 'processes': {}, 'complete': False,
                       'truncated': False}
            snapshots.append(current)
            process = None
        elif current is not None and line == 'STARTUP_SNAPSHOT_END':
            current['complete'] = True
            current, process = None, None
        elif current is not None and line == 'STARTUP_SNAPSHOT_TRUNCATED=1':
            current['truncated'] = True
        elif current is not None and re.fullmatch(r'STARTUP_PID=\d+', line):
            pid = int(line.split('=')[1])
            process = {'pid': pid}
            current['processes'][pid] = process
        elif current is not None and process is not None and line.startswith('CMD='):
            process['cmdline'] = line[4:]
        elif current is not None and process is not None and (match := STAT.fullmatch(line)):
            process.update(state=match[1], ppid=int(match[2]), utime=int(match[3]),
                           stime=int(match[4]), start_ticks=int(match[5]))
    return snapshots


def compare(snapshots):
    out = {'ok': False, 'snapshots': len(snapshots), 'matched': [], 'warnings': [],
           'cpu_accounting_valid': False}
    if len(snapshots) != 2 or not all(s['complete'] and not s['truncated'] for s in snapshots):
        out['warnings'].append('need two complete, untruncated snapshots from one boot')
        return out
    before, after = snapshots
    out['wall_interval_s'] = after['epoch'] - before['epoch']
    if out['wall_interval_s'] <= 0:
        out['warnings'].append('wall clock interval is not positive')
        return out
    for pid, left in before['processes'].items():
        right = after['processes'].get(pid)
        if right is None or 'start_ticks' not in left or 'start_ticks' not in right:
            continue
        if left['start_ticks'] <= 0 or right['start_ticks'] <= 0:
            out['warnings'].append(f'PID {pid} has no reliable creation time')
            continue
        if left['start_ticks'] != right['start_ticks']:
            continue
        delta = (right['utime'] + right['stime']) - (left['utime'] + left['stime'])
        if delta < 0:
            out['warnings'].append(f'negative CPU tick delta for PID {pid}')
            continue
        out['matched'].append({'pid': pid, 'ppid_before': left['ppid'],
                               'ppid_after': right['ppid'], 'start_ticks': left['start_ticks'],
                               'state_before': left['state'], 'state_after': right['state'],
                               'cpu_ticks_delta': delta, 'cmdline_before': left.get('cmdline'),
                               'cmdline_after': right.get('cmdline')})
    out['ok'] = True
    out['note'] = ('PID and nonzero start time can associate observations within the run. '
                   'CPU counters are unvalidated and may be placeholders; neither these counters '
                   'nor process states prove progress or deadlock.')
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('console', type=pathlib.Path)
    ap.add_argument('--out', type=pathlib.Path, required=True)
    args = ap.parse_args()
    snapshots = parse_snapshots(args.console.read_text(encoding='utf-8', errors='replace'))
    result = compare(snapshots)
    result['schema'] = 'xk-startup-snapshot-comparison/1'
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'ok': result['ok'], 'snapshots': result['snapshots'],
                      'matched': len(result['matched']), 'warnings': result['warnings']}))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())

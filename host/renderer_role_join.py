#!/usr/bin/env python3
"""Join same-boot renderer roles to bounded process-creation observations."""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta
import json
import pathlib
import re

from startup_snapshot_compare import parse_snapshots

CANDIDATE = re.compile(r'^candidate_pid=(\d+) start=(\d+) parent=(\d+) '
                       r'browser_candidate=(\d+) browser_start=(\d+) role=unknown$')


def parse_time(value):
    # Python accepts up to 6 fractional digits; PowerShell emits 7.
    value = re.sub(r'(\.\d{6})\d+', r'\1', value.replace('Z', '+00:00'))
    return datetime.fromisoformat(value)


def candidates(text):
    rows = []
    for line in text.splitlines():
        match = CANDIDATE.fullmatch(line.strip())
        if match:
            pid, start, parent, browser, browser_start = map(int, match.groups())
            rows.append({'pid': pid, 'start_ticks': start, 'parent': parent,
                         'browser': browser, 'browser_start_ticks': browser_start})
    return rows


def join(snapshots, rows, roles, ordering_proven):
    out = {'identity_valid': False, 'matches': [], 'reasons': []}
    if not ordering_proven:
        out['reasons'].append('role capture was not proven between two successful snapshots')
    if len(snapshots) != 2 or not all(s['complete'] and not s['truncated'] for s in snapshots):
        out['reasons'].append('two complete snapshots are required')
    if not isinstance(roles, dict) or roles.get('ok') is not True:
        out['reasons'].append('Chromium role evidence unavailable')
    if out['reasons']:
        return out
    before, after = (s['processes'] for s in snapshots)
    for row in rows:
        pid, browser = row['pid'], row['browser']
        a, b = before.get(pid, {}), after.get(pid, {})
        ba, bb = before.get(browser, {}), after.get(browser, {})
        pa, pb = before.get(row['parent'], {}), after.get(row['parent'], {})
        if (pid not in (roles.get('renderer_pids') or []) or
                browser not in (roles.get('browser_pids') or []) or
                row['start_ticks'] <= 0 or row['browser_start_ticks'] <= 0):
            continue
        if not (a.get('start_ticks') == b.get('start_ticks') == row['start_ticks'] and
                ba.get('start_ticks') == bb.get('start_ticks') == row['browser_start_ticks'] and
                a.get('ppid') == b.get('ppid') == row['parent'] and
                pa.get('ppid') == pb.get('ppid') == browser and
                pa.get('start_ticks') and pa.get('start_ticks') == pb.get('start_ticks')):
            continue
        delta = row['start_ticks'] - row['browser_start_ticks']
        if delta <= 0:
            continue
        out['matches'].append({**row, 'role': 'renderer', 'creation_delta_ticks': delta,
                               'creation_seconds': delta / 100.0})
    out['identity_valid'] = bool(out['matches'])
    if not out['matches']:
        out['reasons'].append('no renderer with stable identity and ancestry across both snapshots')
    return out


def read(path):
    try:
        return json.loads(path.read_text(encoding='utf-8-sig'))
    except (OSError, ValueError):
        return None


def ordered(trace, role_order):
    try:
        calls = [x for x in trace if x.get('direction') == 'tx' and
                 x.get('text') == 'sh /tmp/xk-startup-process-snapshot.sh']
        if len(calls) != 2:
            return False
        complete = {}
        for event in trace:
            if event.get('direction') == 'rx' and event.get('rc') == 0 and event.get('status') == 'ok':
                complete[event.get('seq')] = event
        if any(c['seq'] not in complete for c in calls):
            return False
        first_rx = complete[calls[0]['seq']]
        first_end = (parse_time(first_rx['at_utc']) if first_rx.get('at_utc') else
                     parse_time(calls[0]['at_utc']) + timedelta(milliseconds=first_rx['elapsed_ms']))
        second_start = parse_time(calls[1]['at_utc'])
        return (first_end <= parse_time(role_order['role_started_utc']) <=
                parse_time(role_order['role_completed_utc']) <= second_start <=
                parse_time(role_order['snapshot_completed_utc']))
    except (KeyError, ValueError, TypeError):
        return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('session', type=pathlib.Path)
    ap.add_argument('--runner-exit', type=int, default=None)
    ap.add_argument('--out', type=pathlib.Path, required=True)
    args = ap.parse_args()
    p = args.session
    text = (p / 'console.log').read_text(encoding='utf-8', errors='replace')
    trace = [json.loads(line) for line in (p / 'tx-trace.jsonl').read_text(encoding='utf-8-sig').splitlines() if line.strip()]
    result = join(parse_snapshots(text), candidates(text), read(p / 'browser-processes.json'),
                  ordered(trace, read(p / 'browser-role-order.json') or {}))
    frame = read(p / 'frame-watch.json') or {}
    page = read(p / 'page-check.json') or {}
    result.update(schema='xk-renderer-role-join/1', session=str(p), runner_exit=args.runner_exit,
                  page_complete=page.get('ok') is True,
                  frame_found=(frame.get('analysis') or {}).get('found') is True)
    result['performance_eligible'] = bool(result['identity_valid'] and args.runner_exit == 0 and
                                          result['page_complete'] and result['frame_found'])
    result['clock'] = 'guest monotonic procfs starttime, 100 ticks/second; interval is process creation to process creation'
    result['limitation'] = 'candidate polling can miss short-lived processes; sampled role is not necessarily the first renderer'
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'identity_valid': result['identity_valid'], 'matches': len(result['matches']),
                      'performance_eligible': result['performance_eligible'], 'reasons': result['reasons']}))
    return 0 if result['identity_valid'] else 1


if __name__ == '__main__':
    raise SystemExit(main())

#!/usr/bin/env python3
"""Associate CDP roles with stable guest identities after a failed attempt."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from renderer_role_join import ordered
from startup_snapshot_compare import parse_snapshots


def correlate(snapshots, roles, ordering_proven):
    result = {'ok': False, 'matches': [], 'unmatched': [], 'reasons': []}
    if not ordering_proven:
        result['reasons'].append('role query was not bracketed by successful snapshots')
    if len(snapshots) != 2 or not all(s['complete'] and not s['truncated'] for s in snapshots):
        result['reasons'].append('two complete untruncated snapshots are required')
    if not isinstance(roles, dict) or roles.get('ok') is not True:
        result['reasons'].append('browser role query failed')
    if result['reasons']:
        return result
    first, second = (s['processes'] for s in snapshots)
    for role in roles.get('processes', []):
        pid, kind = role.get('id'), role.get('type')
        a, b = first.get(pid, {}), second.get(pid, {})
        if (not isinstance(pid, int) or not isinstance(kind, str) or
                not a.get('start_ticks') or a.get('start_ticks') != b.get('start_ticks') or
                not isinstance(a.get('ppid'), int) or a.get('ppid') != b.get('ppid') or
                not isinstance(a.get('state'), str) or not isinstance(b.get('state'), str) or
                a['state'] in ('Z', 'X') or b['state'] in ('Z', 'X')):
            result['unmatched'].append({'pid': pid, 'role': kind})
            continue
        result['matches'].append({'pid': pid, 'role': kind, 'start_ticks': a['start_ticks'],
                                  'ppid': a['ppid'], 'state_before': a['state'], 'state_after': b['state']})
    result['ok'] = any(x['role'] == 'browser' for x in result['matches'])
    result['note'] = ('Only identities stable around this role query are associated. '
                      'Missing roles do not prove process exit; state and unvalidated CPU counters do not prove deadlock.')
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('session', type=Path)
    args = ap.parse_args()
    p = args.session
    try:
        snapshots = parse_snapshots((p / 'console.log').read_text(encoding='utf-8', errors='replace'))
        roles = json.loads((p / 'failure-browser-processes.json').read_text(encoding='utf-8-sig'))
        order = json.loads((p / 'failure-role-order.json').read_text(encoding='utf-8-sig'))
        trace = [json.loads(line) for line in (p / 'tx-trace.jsonl').read_text(encoding='utf-8-sig').splitlines() if line.strip()]
        result = correlate(snapshots, roles, ordered(trace, order))
    except (OSError, ValueError, TypeError) as exc:
        result = {'ok': False, 'matches': [], 'unmatched': [], 'reasons': [str(exc)]}
    result['schema'] = 'xk-failure-role-analysis/1'
    (p / 'failure-role-analysis.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())

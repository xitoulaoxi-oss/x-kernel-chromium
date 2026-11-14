"""Fail-closed same-browser window check from one session's raw observations."""
from __future__ import annotations

from datetime import datetime, timedelta
import json
from pathlib import Path
import re

ANSI = re.compile(r'\x1b\[[0-9;?]*[a-zA-Z]')
ROW = re.compile(r'F2_WINDOW id=(0x[0-9a-f]+) pid=(\d+) start=(\d+)')
ACTIVE = re.compile(r'F2_ACTIVE id=(0x[0-9a-f]+)')
SCRIPT = '/tmp/xk-f2-windows-identity.sh'


def snapshots(text):
    result, current = [], None
    for line in ANSI.sub('', text).splitlines():
        line = line.strip()
        if line == 'F2_WINDOW_ID_BEGIN':
            if current is not None:
                return []
            current = {'windows': {}, 'active': None}
        elif line == 'F2_WINDOW_ID_END':
            if current is None:
                return []
            result.append(current)
            current = None
        else:
            match = ROW.fullmatch(line)
            if match and current is not None:
                wid, pid, start = match.groups()
                if wid in current['windows']:
                    return []
                current['windows'][wid] = (int(pid), int(start))
            active = ACTIVE.fullmatch(line)
            if active and current is not None:
                if current['active'] is not None:
                    return []
                current['active'] = active.group(1)
    return [] if current is not None else result


def time(value):
    return datetime.fromisoformat(re.sub(r'(\.\d{6})\d+', r'\1', value.replace('Z', '+00:00')))


def assess(text, trace, order, roles):
    fail = lambda reason: {'ok': False, 'reason': reason}
    if 'N4 fallback: second instance, own profile' in text:
        return fail('second window used a separate browser instance')
    observed = snapshots(text)
    try:
        calls = [x for x in trace if x.get('direction') == 'tx' and x.get('text') == 'sh ' + SCRIPT]
        completed = {x.get('seq'): x for x in trace if x.get('direction') == 'rx'
                     and x.get('status') == 'ok' and x.get('rc') == 0}
        if len(calls) < 4 or len(observed) != len(calls) or any(x['seq'] not in completed for x in calls):
            return fail('missing or incomplete window snapshots')
        before_role = calls[-2]
        before_rx = completed[before_role['seq']]
        before_end = (time(before_rx['at_utc']) if before_rx.get('at_utc') else
                      time(before_role['at_utc']) + timedelta(milliseconds=before_rx['elapsed_ms']))
        last_start = time(calls[-1]['at_utc'])
        if order['snapshot_script'] != SCRIPT or not (before_end <= time(order['role_started_utc']) <=
                time(order['role_completed_utc']) <= last_start <= time(order['snapshot_completed_utc'])):
            return fail('browser role was not captured between window snapshots')
        browser_pids = roles['browser_pids'] if roles['ok'] is True else []
        if len(browser_pids) != 1:
            return fail('a single Chromium browser role is required')
        browser = browser_pids[0]
        common = {wid: identity for wid, identity in observed[0]['windows'].items()
                  if all(s['windows'].get(wid) == identity for s in observed[1:])
                  and identity[0] == browser and identity[1] > 0}
        if len(common) < 2:
            return fail('two stable windows owned by the observed browser were not proven')
        active = [s['active'] for s in observed[:3]]
        if not (all(wid in common for wid in active) and active[0] == active[2] and active[0] != active[1]):
            return fail('active windows did not demonstrate A -> B -> A')
        return {'ok': True, 'browser_pid': browser, 'windows': common, 'active_sequence': active}
    except (KeyError, TypeError, ValueError, OverflowError):
        return fail('window, role, or ordering evidence is invalid')


def assess_session(path: Path):
    try:
        text = (path / 'console.log').read_text(encoding='utf-8', errors='replace')
        trace = [json.loads(line) for line in (path / 'tx-trace.jsonl').read_text(encoding='utf-8-sig').splitlines() if line.strip()]
        order = json.loads((path / 'browser-role-order.json').read_text(encoding='utf-8-sig'))
        roles = json.loads((path / 'browser-processes.json').read_text(encoding='utf-8-sig'))
        return assess(text, trace, order, roles)
    except (OSError, ValueError, TypeError):
        return {'ok': False, 'reason': 'required same-session evidence is missing or malformed'}

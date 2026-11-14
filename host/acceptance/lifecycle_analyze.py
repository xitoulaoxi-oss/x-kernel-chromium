#!/usr/bin/env python3
"""Browser/Xorg/JWM lifecycle coverage from the F4 session's raw life log.

The guest log lines (catted at the end of the session) are:
  LIFESTART epoch=...
  NEW t=... pid=... comm=... ppid=... start=... type=...
  ALIVE t=... pids= <pid:comm ...>
  LIFEEND epoch=...
Coverage is per PID+starttime: a missing sample is a gap, a new browser PID is
a restart, and renderer churn is listed as generations.
"""
import argparse
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
ANSI = re.compile(r'\x1b\[[0-9;]*[A-Za-z]')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--session', required=True)
    ap.add_argument('--out', required=True)
    args = ap.parse_args()
    d = pathlib.Path(args.session)
    if not d.is_absolute():
        d = ROOT / d
    text = ANSI.sub('', (d / 'console.log').read_text(encoding='utf-8', errors='replace'))
    new = {}
    for m in re.finditer(r'(?m)^NEW t=([\d.]+) pid=(\d+) comm=(\S+) ppid=(\d+) start=(\d+) type=(\w+)', text):
        pid = int(m.group(2))
        new[pid] = {'pid': pid, 'comm': m.group(3), 'ppid': int(m.group(4)),
                    'start': int(m.group(5)), 'type': m.group(6), 'first_t': float(m.group(1))}
    samples = []
    for m in re.finditer(r'(?m)^ALIVE t=([\d.]+) pids=(.*)$', text):
        t = float(m.group(1))
        pids = {}
        for item in m.group(2).split():
            if ':' in item:
                pid, comm = item.split(':', 1)
                pids[int(pid)] = comm
        samples.append((t, pids))
    if not samples:
        raise SystemExit('no ALIVE samples in the console transcript')
    known = {pid: rec for pid, rec in new.items()}
    # classify
    for pid, rec in known.items():
        if rec['comm'] == 'Xorg':
            rec['role'] = 'xorg'
        elif rec['comm'] == 'jwm':
            rec['role'] = 'jwm'
        elif rec['type'] == 'renderer':
            rec['role'] = 'renderer'
        elif rec['type'] in ('zygote', 'utility', 'gpu'):
            rec['role'] = rec['type']
        else:
            rec['role'] = 'browser'
    # presence intervals / missing samples
    def coverage(pid):
        seen = [t for t, pids in samples if pid in pids]
        if not seen:
            return None
        missing = 0
        last = None
        for t, pids in samples:
            if pid in pids:
                if last is not None and t - last > 10:
                    missing += 1
                last = t
        return {'first_t': seen[0], 'last_t': seen[-1], 'seen': len(seen),
                'missing_sample_windows': missing}
    browser = [p for p, r in known.items() if r['role'] == 'browser']
    xorg = [p for p, r in known.items() if r['role'] == 'xorg']
    jwm = [p for p, r in known.items() if r['role'] == 'jwm']
    renderers = [p for p, r in known.items() if r['role'] == 'renderer']
    browser.sort(key=lambda p: known[p]['first_t'])
    doc = {
        'schema': 'xk-lifecycle/1',
        'session': d.name,
        'samples': len(samples),
        'window': {'first': samples[0][0], 'last': samples[-1][0],
                   'span_s': round(samples[-1][0] - samples[0][0], 3)},
        'browser': {
            'pids': browser,
            'restarts': max(0, len(browser) - 1),
            'coverage': {str(p): coverage(p) for p in browser},
            'start_ticks': {str(p): known[p]['start'] for p in browser},
        },
        'xorg': {'pids': xorg, 'coverage': {str(p): coverage(p) for p in xorg},
                 'start_ticks': {str(p): known[p]['start'] for p in xorg}},
        'jwm': {'pids': jwm, 'coverage': {str(p): coverage(p) for p in jwm}},
        'renderers': {
            'count': len(renderers),
            'pids': renderers,
            'coverage': {str(p): coverage(p) for p in renderers},
            'start_ticks': {str(p): known[p]['start'] for p in renderers},
            'generations': len(renderers),
        },
        'roles': {str(p): known[p]['role'] for p in known},
        'continuous_browser': len(browser) == 1 and all(
            (coverage(p) or {}).get('missing_sample_windows', 1) == 0 for p in browser),
        'continuous_xorg': len(xorg) == 1 and all(
            (coverage(p) or {}).get('missing_sample_windows', 1) == 0 for p in xorg),
        'oom_markers': re.findall(r'(?i)(out of memory|oom-kill|killed process)', text),
    }
    out = pathlib.Path(args.out)
    if not out.is_absolute():
        out = ROOT / out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({k: doc[k] for k in ('samples', 'window', 'browser', 'xorg', 'renderers', 'continuous_browser', 'continuous_xorg', 'oom_markers')}, ensure_ascii=False, indent=1)[:2500])
    print('wrote', out)


if __name__ == '__main__':
    main()

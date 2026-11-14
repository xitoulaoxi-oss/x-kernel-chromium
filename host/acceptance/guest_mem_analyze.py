#!/usr/bin/env python3
"""Whole-guest memory qualification from the F4 session's raw sampler output.

The console transcript contains the sampler's raw lines (catted at the end of
the session) plus the in-guest report.  The qualification object is the guest's
actual used memory: RAM (4 GiB) minus MemFree, which counts the managed pool
usage (kernel, desktop, browser, caches) plus the outside-pool reserve
(RAM - MemTotal).  MemAvailable is recorded but never used for the verdict.
"""
import argparse
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
RAM_KB = 4194304
BUDGET = 1500000000
ANSI = re.compile(r'\x1b\[[0-9;]*[A-Za-z]')


def load(p):
    try:
        return json.loads(p.read_text(encoding='utf-8-sig'))
    except (OSError, ValueError):
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--session', required=True)
    ap.add_argument('--out', required=True)
    args = ap.parse_args()
    d = pathlib.Path(args.session)
    if not d.is_absolute():
        d = ROOT / d
    text = ANSI.sub('', (d / 'console.log').read_text(encoding='utf-8', errors='replace'))
    report = None
    m = re.search(r'MEMREPORT n=(\d+) start=(\S+) end=(\S+) first=([\d.]+) last=([\d.]+) max_gap=([\d.]+) peak_used_kb=(\d+) peak_used_bytes=(\d+) peak_t=([\d.]+) min_used_kb=(\d+)', text)
    if m:
        report = {'n': int(m.group(1)), 'start': m.group(2), 'end': m.group(3),
                  'first': float(m.group(4)), 'last': float(m.group(5)),
                  'max_gap': float(m.group(6)), 'peak_used_kb': int(m.group(7)),
                  'peak_used_bytes': int(m.group(8)), 'peak_t': float(m.group(9)),
                  'min_used_kb': int(m.group(10))}
    rows = []
    for line in text.splitlines():
        parts = line.strip().split()
        if len(parts) == 12:
            # The guest date may print a literal N for %N; keep the whole-second
            # timestamp rather than dropping the sample.
            stamp = parts[0].rstrip('N')
            try:
                vals = [float(stamp)] + [int(x) for x in parts[1:]]
            except ValueError:
                continue
            rows.append(vals)
    if not rows:
        raise SystemExit('no raw memory samples in the console transcript')
    used_kb = [RAM_KB - r[2] for r in rows]
    peak_i = max(range(len(rows)), key=lambda i: used_kb[i])
    peak = rows[peak_i]
    gaps = [round(rows[i][0] - rows[i - 1][0], 3) for i in range(1, len(rows))]
    doc = {
        'schema': 'xk-guest-memory/1',
        'session': d.name,
        'object': 'Actual used physical memory of the entire guest (kernel, desktop, browser and caches)',
        'formula': 'sum of (RAM 4 GiB - MemFree) over samples; the outside-pool reserve is RAM - MemTotal',
        'ram_kb': RAM_KB,
        'reserved_scope': {
            'memtotal_kb': peak[1],
            'outside_pool_kb': RAM_KB - peak[1],
            'note': 'RAM - MemTotal is the kernel/DTB/reserved region that is not in the managed pool; counting RAM - MemFree includes it once',
        },
        'window': {'first': rows[0][0], 'last': rows[-1][0],
                   'span_s': round(rows[-1][0] - rows[0][0], 3),
                   'n': len(rows),
                   'max_gap_s': max(gaps) if gaps else None,
                   'median_gap_s': sorted(gaps)[len(gaps) // 2] if gaps else None,
                   'coverage': 'from the first setup script (before the desktop) through the 10-load hold; the pre-script boot phase is not sampled',
                   'start_epoch': rows[0][0], 'end_epoch': rows[-1][0]},
        'peak': {
            'used_bytes': used_kb[peak_i] * 1024,
            'used_kb': used_kb[peak_i],
            'at_epoch': peak[0],
            'memtotal_kb': peak[1], 'memfree_kb': peak[2], 'memavailable_kb': peak[3],
            'buffers_kb': peak[4], 'cached_kb': peak[5], 'sreclaimable_kb': peak[6],
            'shmem_kb': peak[7], 'slab_kb': peak[8], 'pagetables_kb': peak[9],
            'kernelstack_kb': peak[10], 'anonpages_kb': peak[11],
            'pool_used_kb': peak[1] - peak[2],
        },
        'min_used_kb': min(used_kb),
        'in_guest_report': report,
        'budget_bytes': BUDGET,
        'verdict': 'PASS' if used_kb[peak_i] * 1024 <= BUDGET else 'FAIL',
        'top': [
            {'epoch': rows[i][0], 'used_bytes': used_kb[i] * 1024,
             'memfree_kb': rows[i][2], 'cached_kb': rows[i][5], 'anonpages_kb': rows[i][11]}
            for i in sorted(range(len(rows)), key=lambda i: used_kb[i], reverse=True)[:3]
        ],
        'load_schedule': load(d / 'load-schedule.json'),
    }
    out = pathlib.Path(args.out)
    if not out.is_absolute():
        out = ROOT / out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({k: doc[k] for k in ('object', 'window', 'peak', 'budget_bytes', 'verdict', 'in_guest_report')}, ensure_ascii=False, indent=1)[:1800])
    print('wrote', out)


if __name__ == '__main__':
    main()

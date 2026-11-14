#!/usr/bin/env python3
"""Aggregate whole-guest memory windows into one qualification result."""
import argparse
import json
import pathlib
import statistics
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', required=True)
    ap.add_argument('--sessions', required=True, help='comma separated session dirs')
    ap.add_argument('--out', required=True)
    ap.add_argument('--budget', type=int, default=1500000000)
    args = ap.parse_args()
    base = pathlib.Path(args.base)
    if not base.is_absolute():
        base = ROOT / base
    rows = []
    for name in args.sessions.split(','):
        name = name.strip()
        if not name:
            continue
        p = base / ('guest-memory-' + name + '.json')
        if not p.is_file():
            rows.append({'session': name, 'error': 'missing ' + str(p)})
            continue
        j = json.loads(p.read_text(encoding='utf-8'))
        rows.append({'session': name, 'peak_bytes': j['peak']['used_bytes'],
                     'n': j['window']['n'], 'span_s': j['window']['span_s'],
                     'max_gap_s': j['window']['max_gap_s'],
                     'verdict': j['verdict'], 'file': str(p.relative_to(ROOT))})
    peaks = [r['peak_bytes'] for r in rows if 'peak_bytes' in r]
    doc = {
        'schema': 'xk-guest-memory-qualification/1',
        'object': 'whole-guest actual used peak (RAM - MemFree)',
        'budget_bytes': args.budget,
        'sessions': rows,
        'valid': len(peaks),
        'median_peak_bytes': int(statistics.median(peaks)) if peaks else None,
        'max_peak_bytes': max(peaks) if peaks else None,
        'verdict': ('PASS' if peaks and max(peaks) <= args.budget and len(peaks) >= 5
                    else ('PASS_FEWER_THAN_5' if peaks and max(peaks) <= args.budget else
                          ('FAIL' if peaks and max(peaks) > args.budget else 'UNVERIFIED'))),
        'requirement': 'at least 5 valid same-protocol windows',
    }
    out = pathlib.Path(args.out)
    if not out.is_absolute():
        out = ROOT / out
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({k: doc[k] for k in ('valid', 'median_peak_bytes', 'max_peak_bytes', 'verdict')}, indent=1))
    for r in rows:
        print(r.get('session'), r.get('peak_bytes'), r.get('n'), r.get('verdict'), r.get('error', ''))
    return 0


if __name__ == '__main__':
    sys.exit(main())

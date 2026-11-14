#!/usr/bin/env python3
"""Aggregate simultaneous process RSS snapshots without inventing missing values."""
from __future__ import annotations

import argparse
import json
import pathlib
import re


def integer(value):
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def aggregate(doc):
    result = {'valid': False, 'samples': [], 'peak_bytes': None, 'reasons': []}
    reasons = result['reasons']
    if not isinstance(doc, dict):
        reasons.append('malformed input')
        return result
    window = doc.get('window') or {}
    if not isinstance(window, dict):
        reasons.append('malformed sampling window')
        return result
    samples = doc.get('samples') or []
    if not isinstance(samples, list) or not samples:
        reasons.append('no samples')
        return result
    start, end, max_gap = (window.get(k) for k in ('start_ns', 'end_ns', 'max_gap_ns'))
    if not all(integer(x) for x in (start, end, max_gap)) or end <= start or max_gap == 0:
        reasons.append('invalid sampling window or gap bound')
        return result
    expected_boot, expected_candidate = doc.get('boot_id'), doc.get('candidate_id')
    if not isinstance(expected_boot, str) or not expected_boot or not isinstance(expected_candidate, str) or not expected_candidate:
        reasons.append('missing boot or candidate identity')
    expected_hash = doc.get('kernel_sha256')
    if not isinstance(expected_hash, str) or not re.fullmatch(r'[0-9a-fA-F]{64}', expected_hash):
        reasons.append('missing or invalid kernel hash')
    browser = (doc.get('browser_pid'), doc.get('browser_start_ticks'))
    if not all(integer(x) and x > 0 for x in browser):
        reasons.append('missing browser identity')
    times = []
    for index, sample in enumerate(samples):
        if not isinstance(sample, dict):
            reasons.append(f'sample {index}: malformed')
            continue
        t = sample.get('monotonic_ns')
        if not integer(t) or not start <= t <= end:
            reasons.append(f'sample {index}: invalid monotonic timestamp')
            continue
        times.append(t)
        if (sample.get('boot_id') != expected_boot or sample.get('candidate_id') != expected_candidate or
                sample.get('kernel_sha256') != expected_hash):
            reasons.append(f'sample {index}: boot or candidate mismatch')
        if sample.get('tree_complete') is not True or sample.get('identity_valid') is not True:
            reasons.append(f'sample {index}: incomplete process tree or identity')
        processes = sample.get('processes')
        if not isinstance(processes, list) or not processes:
            reasons.append(f'sample {index}: no process measurements')
            continue
        address_spaces, identities, pids = {}, set(), set()
        sample_ok = True
        for process in processes:
            if not isinstance(process, dict):
                sample_ok = False
                continue
            pid, born, mm, rss = (process.get(k) for k in ('pid', 'start_ticks', 'mm_id', 'rss_bytes'))
            if (not integer(pid) or pid == 0 or not integer(born) or born == 0 or
                    not isinstance(mm, str) or not mm or not integer(rss) or pid in pids):
                sample_ok = False
                continue
            identities.add((pid, born))
            pids.add(pid)
            if mm in address_spaces and address_spaces[mm] != rss:
                sample_ok = False
            address_spaces[mm] = rss
        if browser not in identities:
            sample_ok = False
        if not sample_ok:
            reasons.append(f'sample {index}: invalid identity/RSS or inconsistent shared address space')
            continue
        result['samples'].append({'monotonic_ns': t, 'rss_bytes': sum(address_spaces.values()),
                                  'process_count': len(processes), 'address_spaces': len(address_spaces)})
    if len(times) != len(samples) or any(b <= a for a, b in zip(times, times[1:])):
        reasons.append('timestamps missing, repeated, or out of order')
    elif max([times[0] - start, end - times[-1]] + [b - a for a, b in zip(times, times[1:])]) > max_gap:
        reasons.append('sampling gap exceeds declared bound')
    result['valid'] = not reasons and len(result['samples']) == len(samples)
    if result['valid']:
        result['peak_bytes'] = max(s['rss_bytes'] for s in result['samples'])
    result['scope'] = ('Sum of per-address-space RSS at each instant; shared physical pages across '
                       'different address spaces can be counted more than once. Sampled peak only.')
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('input', type=pathlib.Path)
    ap.add_argument('--out', type=pathlib.Path, required=True)
    args = ap.parse_args()
    doc = json.loads(args.input.read_text(encoding='utf-8-sig'))
    result = aggregate(doc)
    result['schema'] = 'xk-process-group-rss/1'
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'valid': result['valid'], 'peak_bytes': result['peak_bytes'], 'reasons': result['reasons']}))
    return 0 if result['valid'] else 1


if __name__ == '__main__':
    raise SystemExit(main())

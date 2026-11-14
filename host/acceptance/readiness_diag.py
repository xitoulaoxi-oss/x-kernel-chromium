#!/usr/bin/env python3
"""Readiness diagnosis for one control+memory diagnostic session."""
import argparse
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def load(p):
    try:
        return json.loads(p.read_text(encoding="utf-8-sig"))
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
    run = load(d / 'diag-run.json') or load(d / 'smoke-run.json') or {}
    page = load(d / 'page-check.json') or {}
    frame = load(d / 'frame-watch.json') or {}
    analysis = frame.get('analysis') or {}
    text = ANSI.sub('', (d / 'console.log').read_text(encoding='utf-8', errors='replace')) if (d / 'console.log').is_file() else ''
    launch = re.search(r'launch_epoch=(\d+)', text)
    t0 = re.search(r'NET_T0 ([\d.]+)', text)
    mem = re.search(r'MEMREPORT n=(\d+) .*?peak_used_bytes=(\d+)', text)
    launch_epoch = int(launch.group(1)) if launch else None
    t_origin = page.get('time_origin')
    load_end = page.get('page_load_end_ms')
    observed = page.get('observed_at_unix')
    load_end_s = (load_end / 1000.0) if isinstance(load_end, (int, float)) else None
    load_ms = round(load_end - t_origin, 1) if isinstance(load_end, (int, float)) and isinstance(t_origin, (int, float)) else None
    launch_to_load_s = round(load_end_s - launch_epoch, 1) if (load_end_s and launch_epoch) else None
    probe_after_launch_s = round(observed - launch_epoch, 1) if (observed and launch_epoch) else None
    doc = {
        'schema': 'xk-readiness-diagnosis/1',
        'session': str(d.relative_to(ROOT)),
        'arm': run.get('arm'),
        'wait_ready_s': run.get('wait_ready_s'),
        'harness_exit': run.get('harness_exit'),
        'target': {'target_id': page.get('target_id'), 'url': page.get('url'),
                   'title': page.get('title'), 'ready_state': page.get('ready_state'),
                   'body_length': page.get('body_length'), 'h1': page.get('h1')},
        'timing': {'launch_epoch': launch_epoch, 'time_origin': t_origin, 'load_end': load_end,
                   'page_load_ms': load_ms, 'launch_to_load_end_s': launch_to_load_s,
                   'probe_after_launch_s': probe_after_launch_s,
                   't0': float(t0.group(1)) if t0 else None},
        'frame': {'found': analysis.get('found'), 'first_frame_s': analysis.get('first_frame_s'),
                  'colors_at_first_frame': analysis.get('colors_at_first_frame')},
        'memory': {'samples': int(mem.group(1)) if mem else None,
                   'peak_bytes': int(mem.group(2)) if mem else None},
        'page_ok': page.get('ok'),
        'page_error': page.get('error'),
        'late_ready': bool(launch_to_load_s is not None and launch_to_load_s > 60),
        'verdict': 'PASS' if page.get('ok') is True and analysis.get('found') is True else 'FAIL',
        'next_action': ('freeze the 120 s wait into the three-arm protocol' if page.get('ok') is True
                        else 'keep the failure; one same-condition before control; then offline'),
    }
    out = pathlib.Path(args.out)
    if not out.is_absolute():
        out = ROOT / out
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({k: doc[k] for k in ('verdict', 'page_ok', 'late_ready', 'harness_exit')}, indent=1))
    print(json.dumps(doc['timing'], indent=1))
    print(json.dumps(doc['target'], ensure_ascii=False, indent=1)[:600])
    return 0 if doc['verdict'] == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())

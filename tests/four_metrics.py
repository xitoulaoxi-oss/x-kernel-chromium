#!/usr/bin/env python3
"""Assemble the four finals metrics from the sessions that actually measured them.

The four metrics do NOT all come from one tool, and pretending otherwise is how a
report starts lying.  This script reads:

  * page load      -- load-<NN>-after-p1.json in a load session:
                      navigationStart (time_origin) -> loadEventEnd, browser clock
  * peak memory    -- "HB t=<unix> chrome=<n> mem_mb=<m>" heartbeat lines in the
                      same session's console.log: guest-wide used memory, 1/min
  * startup first frame / renderer first_seen / stage marks
                   -- a host/perf_run.py report (frame watch + guest marks)

Every value carries its source, unit, sample count and validity.  A metric with no
valid samples is reported as null with a reason, never as 0.

Usage:
  python tests/four_metrics.py --load <load-session> --perf <perf-report.json> \
      --out evidence/reports/four-metrics.json
"""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import re
import statistics
import sys

ANSI = b'\x1b'


def load_json(path: pathlib.Path):
    try:
        return json.loads(path.read_text(encoding='utf-8-sig'))
    except (OSError, ValueError):
        return None


def strip_ansi(text: str) -> str:
    out, i = [], 0
    while i < len(text):
        if text[i] == '\x1b' and i + 1 < len(text) and text[i + 1] == '[':
            i += 2
            while i < len(text) and not text[i].isalpha():
                i += 1
            i += 1
            continue
        out.append(text[i])
        i += 1
    return ''.join(out)


def page_load_samples(session: pathlib.Path):
    rows = []
    patterns = ('load-*-after-p1.json', 'step-*-page.json', 'step-*-css.json', 'step-*-js.json',
                'page-check.json')
    files = []
    for pat in patterns:
        files.extend(sorted(session.glob(pat)))
    seen_nav = set()
    for path in files:
        doc = load_json(path)
        if (not isinstance(doc, dict) or not doc.get('ok') or
                not isinstance(doc.get('navigation_id'), str) or not doc['navigation_id'].strip() or
                not isinstance(doc.get('url'), str) or not doc['url'].strip()):
            continue
        # Two probes of the same document are one navigation, not two samples.
        nav = doc.get('navigation_id')
        if nav and nav in seen_nav:
            continue
        if nav:
            seen_nav.add(nav)
        t0, t1 = doc.get('time_origin'), doc.get('page_load_end_ms')
        if (isinstance(t0, bool) or isinstance(t1, bool) or
                not isinstance(t0, (int, float)) or not isinstance(t1, (int, float)) or
                not math.isfinite(t0) or not math.isfinite(t1) or t1 <= t0):
            continue
        rows.append({
            'file': path.name,
            'url': doc.get('url'),
            'navigation_id': doc.get('navigation_id'),
            'load_ms': round(t1 - t0, 1),
            'dom_content_loaded_ms': round((doc.get('dom_content_loaded_ms') or 0) - t0, 1)
            if doc.get('dom_content_loaded_ms') else None,
            'ready_state': doc.get('ready_state'),
        })
    return rows


def guest_memory_samples(session: pathlib.Path):
    console = session / 'console.log'
    if not console.is_file():
        return []
    text = strip_ansi(console.read_text(encoding='utf-8', errors='replace'))
    rows = []
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith('HB t='):
            continue
        kv = {}
        for part in line.split()[1:]:
            if '=' in part:
                k, v = part.split('=', 1)
                kv[k] = v
        try:
            rows.append({'t_unix': int(kv['t']), 'chrome_procs': int(kv['chrome']),
                         'guest_used_mb': int(kv['mem_mb'])})
        except (KeyError, ValueError):
            continue
    return rows


def stats(values):
    if not values:
        return None
    return {
        'n': len(values),
        'median': round(statistics.median(values), 2),
        'min': round(min(values), 2),
        'max': round(max(values), 2),
        'spread': round(max(values) - min(values), 2),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--load', action='append', default=[],
                    help='one or more session directories; page-load samples are pooled')
    ap.add_argument('--perf', action='append', default=[],
                    help='one or more perf_run.py reports; all runs are pooled')
    ap.add_argument('--out', default='evidence/reports/four-metrics.json')
    args = ap.parse_args()

    result = {'schema': 'xk-four-metrics/1', 'metrics': {}, 'sources': {}}

    # --- page load -------------------------------------------------------
    if args.load:
        sessions = [pathlib.Path(p) for p in args.load]
        samples, seen = [], set()
        for session in sessions:
            for row in page_load_samples(session):
                key = row.get('navigation_id') or (str(session), row['file'])
                if key in seen:
                    continue
                seen.add(key)
                row['session'] = str(session)
                samples.append(row)
        values = [s['load_ms'] for s in samples]
        by_url = {url: stats([s['load_ms'] for s in samples if s['url'] == url])
                  for url in sorted({s['url'] for s in samples})}
        one_url = len(by_url) == 1
        complete = all(s['ready_state'] == 'complete' for s in samples)
        # A directory is not proof of a cold boot or a particular candidate.
        # Require explicit per-session provenance and distinct boot identities.
        provenance = {str(s): load_json(s / 'measurement.json') for s in sessions}
        required = ('boot_id', 'candidate_id', 'kernel_sha256', 'config_sha256',
                    'rootfs_sha256', 'page_sha256', 'launcher_sha256', 'protocol_id', 'cache_mode')
        used = {s['session'] for s in samples}
        metadata_ok = all(isinstance(provenance.get(s), dict) and
                          all(isinstance(provenance[s].get(k), str) and provenance[s][k].strip()
                              for k in required) and
                          all(re.fullmatch(r'[0-9a-fA-F]{64}', provenance[s][k])
                              for k in ('kernel_sha256', 'config_sha256', 'rootfs_sha256',
                                        'page_sha256', 'launcher_sha256')) and
                          provenance[s]['cache_mode'] == 'cold' for s in used)
        grouped = ('candidate_id', 'kernel_sha256', 'config_sha256', 'rootfs_sha256',
                   'page_sha256', 'launcher_sha256', 'protocol_id')
        groups = {tuple(provenance[s][k] for k in grouped) for s in used} if metadata_ok else set()
        boots = [provenance[s]['boot_id'] for s in used] if metadata_ok else []
        cold_independent = (metadata_ok and len(groups) == 1 and
                            len(boots) == len(set(boots)) and len(samples) == len(used))
        result['sources']['page_load'] = [str(s) for s in sessions]
        result['metrics']['page_load'] = {
            'name': '页面加载 navigationStart->loadEventEnd',
            'unit': 'ms',
            'clock': 'browser time origin (performance.timeOrigin), per document',
            'samples': samples,
            'by_url': by_url,
            # A pooled median across URLs is not this metric: it mixes documents
            # with different paint costs.  Only a single-URL group of >=5 complete
            # cold loads is a valid sample set.
            'summary': stats(values) if one_url else None,
            'valid': bool(samples) and one_url and len(values) >= 5 and complete and cold_independent,
            'reason': ('mixed URLs: ' + ', '.join(sorted(by_url)) if not one_url else
                       'missing or inconsistent provenance, or not one cold navigation per boot'
                       if not cold_independent else
                       'fewer than five complete samples' if len(values) < 5 or not complete else None),
            'provenance': provenance,
            'caveat': 'cold loads only (one navigation per session); the load-schedule reloads are '
                      'warm-cache reloads and are not mixed in',
        }
        mem = []
        for session in sessions:
            mem.extend(guest_memory_samples(session))
        if mem:
            first = mem[0]['t_unix']
            window = [m for m in mem]
            peak = max(window, key=lambda m: m['guest_used_mb'])
            result['sources']['peak_memory'] = [str(s / 'console.log') for s in sessions]
            result['metrics']['peak_memory'] = {
                'name': '峰值内存（客机整体 used）',
                'unit': 'MiB',
                'object': 'guest-wide MemTotal-MemFree sampled once per minute by the heartbeat',
                'window_s': window[-1]['t_unix'] - first,
                'samples': window,
                'peak': peak,
                'median': statistics.median([m['guest_used_mb'] for m in window]),
                # The finals metric is the Chromium process-group peak.  This
                # series is the guest-wide MemTotal-MemFree number, so it is
                # kept as an observational control and never marked valid.
                'valid': False,
                'reason': 'guest-wide used memory, not the Chromium process-group RSS/PSS',
                'observational_only': True,
                'caveat': 'a once-per-minute sample is a sampled peak, not a continuous high-water mark; '
                          'it is NOT the Chromium process total and NOT the host QEMU working set',
            }

    # --- startup metrics from perf_run reports ---------------------------
    if args.perf:
        per_run = []
        pooled = []
        for report_path in args.perf:
            doc = load_json(pathlib.Path(report_path)) or {}
            pooled.append(report_path)
            for sample in doc.get('samples') or []:
                sample['_report'] = report_path
                per_run.append(sample)
        result['sources']['perf'] = pooled
        for key, name, unit in (
            ('first_frame_s', '启动首帧（launch 派发 -> 首个有内容帧）', 's'),
            ('first_frame_bracket_s', '启动首帧保守上界', 's'),
            ('renderer_s', 'renderer first_seen（非真实创建事件）', 's'),
            ('chrome_s', '浏览器进程出现', 's'),
            ('xorg_s', 'X 就绪', 's'),
            ('jwm_s', '窗口管理器就绪', 's'),
        ):
            values = [s[key] for s in per_run if isinstance(s.get(key), (int, float))]
            if not values:
                continue
            entry = {
                'name': name, 'unit': unit, 'samples': values, 'summary': stats(values),
                # Historical reports do not carry enough identity/protocol
                # information to establish that samples are comparable.
                'valid': False,
                'reason': 'sample provenance and comparable protocol not established',
                'caveat': ('frame watch cadence is 10 s: the value is a bracket, not a timestamp'
                           if 'frame' in key else
                           'first_seen from a 1 Hz poll; creation_valid=false'
                           if key == 'renderer_s' else 'guest console mark, 1 s resolution'),
            }
            # The task book's creation metric is a timed event at the real
            # creation instant.  A 1 Hz first_seen is a counter and must not be
            # marked valid no matter how many samples it has.
            if key == 'renderer_s':
                entry['valid'] = False
                entry['creation_valid'] = False
                entry['reason'] = 'first_seen of a zygote child at 1 Hz, not a timed creation event'
            result['metrics'][key] = entry

    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    for key, m in result['metrics'].items():
        s = m.get('summary') or {}
        peak = m.get('peak', {}).get('guest_used_mb') if isinstance(m.get('peak'), dict) else None
        print(f"{key:22s} n={s.get('n','-'):>3} median={s.get('median','-'):>8} "
              f"min={s.get('min','-'):>8} max={s.get('max','-'):>8} valid={m['valid']}"
              + (f" peak_mb={peak}" if peak is not None else ''))
    print(f"wrote {out}")
    return 0


if __name__ == '__main__':
    sys.exit(main())

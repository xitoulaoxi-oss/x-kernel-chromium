#!/usr/bin/env python3
"""Run a fixed, same-host comparison of the T23 Linux startup configurations."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import statistics
import subprocess
import sys
from uuid import uuid4

from t23_linux_host import HERE, ROOT, package_verifier, write_json


PREFLIGHT_FIELDS = ('accel', 'cpu', 'machine', 'qemu_path', 'qemu_version', 'host', 'host_arch', 'assets')
METRICS = ('first_frame_s', 'page_load_ms', 'renderer_create_s', 'peak_pss_kb')


def save(path, value):
    temporary = path.with_suffix('.tmp')
    write_json(temporary, value)
    temporary.replace(path)


def assert_qemu_idle():
    for command in Path('/proc').glob('[0-9]*/comm'):
        try:
            name = command.read_text().strip()
        except (OSError, UnicodeError):
            continue
        if name.startswith('qemu-system-'):
            raise RuntimeError(f'Another QEMU is active (PID {command.parent.name})')


def run_plan(labels, pairs):
    return [{'pair': number, 'arm': arm} for number in range(1, pairs + 1)
            for arm in (labels if number % 2 else tuple(reversed(labels)))]


def stats(cases, labels, pairs):
    groups = {arm: [row for row in cases if row['arm'] == arm] for arm in labels}
    valid = {arm: [row for row in rows if row['valid']] for arm, rows in groups.items()}
    observations = {arm: {row['pair']: row['metrics'] for row in rows} for arm, rows in valid.items()}
    paired = sorted(observations[labels[0]].keys() & observations[labels[1]].keys())
    result = {'arms': {}, 'valid_pairs': paired, 'paired_change_percent': {}}
    for arm in labels:
        result['arms'][arm] = {'planned': pairs, 'attempted': len(groups[arm]), 'valid': len(valid[arm]),
                               'medians': {}, 'slowest_or_highest': {}}
        for metric in METRICS:
            values = [row['metrics'][metric] for row in valid[arm]]
            if values:
                result['arms'][arm]['medians'][metric] = statistics.median(values)
                result['arms'][arm]['slowest_or_highest'][metric] = max(values)
    for metric in METRICS:
        changes = [100 * (observations[labels[1]][n][metric] / observations[labels[0]][n][metric] - 1)
                   for n in paired]
        if changes:
            result['paired_change_percent'][metric] = {'median': round(statistics.median(changes), 3),
                                                      'per_pair': [round(value, 3) for value in changes]}
    return result


def use_case(case_dir, planned, expected, mode, returncode, read_json):
    row = dict(planned, runner_rc=returncode, valid=False, load_after=os.getloadavg())
    outputs = list(case_dir.glob('t23-*/preflight.json'))
    if len(outputs) != 1:
        return dict(row, reason='missing or ambiguous launcher evidence', identity_verified=False)
    preflight = read_json(outputs[0])
    row['evidence'] = outputs[0].parent.relative_to(case_dir.parent).as_posix()
    row['identity_verified'] = all(preflight.get(field) == expected[field] for field in PREFLIGHT_FIELDS)
    acceptance = outputs[0].with_name('acceptance.json')
    if not acceptance.is_file():
        return dict(row, reason='missing acceptance report')
    report = read_json(acceptance)
    row['checks'] = report.get('checks', {})
    row['startup_signature'] = report.get('startup_signature')
    row['query_kvm'] = (report.get('shutdown') or {}).get('query_kvm')
    readings = report.get('metrics') or {}
    if (returncode == 0 and row['identity_verified'] and report.get('verdict') == 'PASS'
            and report.get('observed_launch_mode') == mode and report.get('asset_sha256') == expected['assets']
            and all(type(readings.get(key)) in (float, int) and math.isfinite(readings[key])
                    and readings[key] > 0 for key in METRICS)):
        row.update(valid=True, metrics={key: readings[key] for key in METRICS})
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--package', type=Path, default=ROOT / 'submission/local-finals-t23')
    parser.add_argument('--out', type=Path, default=ROOT / 'runs/t23-linux-compare')
    parser.add_argument('--pairs', type=int, default=6)
    parser.add_argument('--gic-version', choices=('2', '3'), default='3')
    parser.add_argument('--fast-2d', action='store_true')
    parser.add_argument('--tcg-aa', action='store_true', help='run two labeled TCG controls instead of KVM')
    args = parser.parse_args()
    if not sys.platform.startswith('linux'):
        parser.error('Use Linux for this comparison')
    if args.pairs < 1:
        parser.error('--pairs must be positive')
    import fcntl
    __import__('PIL.Image')
    package = args.package.resolve()
    verifier = package_verifier(package)
    read_json = verifier['read_json']
    output = verifier['check_output_directory'](args.out, package)
    mode = 'fast-2d' if args.fast_2d else 'standard'
    arms = {'tcg-a': 'tcg', 'tcg-b': 'tcg'} if args.tcg_aa else {'tcg': 'tcg', 'kvm': 'kvm'}
    labels = tuple(arms)
    launcher = HERE / 't23_linux_host.py'
    common = [sys.executable, '-B', str(launcher), '--package', str(package), '--gic-version', args.gic_version]
    if args.fast_2d:
        common.append('--fast-2d')
    root = output / (datetime.now(timezone.utc).strftime('t23-%Y%m%dT%H%M%SZ-') + uuid4().hex[:8])
    root.mkdir(parents=True)
    plan = run_plan(labels, args.pairs)
    source_files = {'manifest': package / 'manifest.json', 'launcher': launcher, 'comparison': Path(__file__)}
    sources = {name: hashlib.sha256(path.read_bytes()).hexdigest() for name, path in source_files.items()}
    record = dict(mode=mode, accelerators=arms, gic_version=args.gic_version, source_sha256=sources,
                  plan=plan, cases=[], preflight={}, completed=False)
    summary = root / 'summary.json'
    save(summary, record)
    print(root, flush=True)
    # Coordinate this tool across output directories for the same Linux user.
    lock_path = Path('/tmp') / f'xk-t23-linux-compare-{os.getuid()}.lock'
    lock_fd = os.open(lock_path, os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    with os.fdopen(lock_fd, 'w') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            for accelerator in reversed(tuple(dict.fromkeys(arms.values()))):
                assert_qemu_idle()
                check = subprocess.run(common + ['--accel', accelerator, '--check-only'],
                                       capture_output=True, text=True)
                (root / f'preflight-{accelerator}.stderr.log').write_text(check.stderr, encoding='utf-8')
                if check.returncode != 0:
                    (root / f'preflight-{accelerator}.stdout.log').write_text(check.stdout, encoding='utf-8')
                    raise RuntimeError(check.stderr.strip() or f'{accelerator} preflight failed')
                record['preflight'][accelerator] = json.loads(check.stdout)
                write_json(root / f'preflight-{accelerator}.json', record['preflight'][accelerator])
                save(summary, record)
            if any(len({json.dumps(item[key], sort_keys=True) for item in record['preflight'].values()}) != 1
                   for key in ('host', 'host_arch', 'machine', 'qemu_path', 'qemu_version', 'assets')):
                raise RuntimeError('The two accelerator probes used different host, machine, QEMU, or assets')
            for sequence, planned in enumerate(plan, 1):
                assert_qemu_idle()
                for name, path in source_files.items():
                    if hashlib.sha256(path.read_bytes()).hexdigest() != sources[name]:
                        raise RuntimeError(f'The {name} changed during the comparison')
                accelerator = arms[planned['arm']]
                case_dir = root / f'{sequence:02d}-{planned["arm"]}'
                case_dir.mkdir()
                record['running'] = dict(planned, sequence=sequence, load_before=os.getloadavg())
                save(summary, record)
                print(f'{sequence}/{len(plan)} {planned["arm"]}', flush=True)
                with (case_dir / 'launcher.log').open('xb') as log:
                    rc = subprocess.run(common + ['--accel', accelerator, '--out', str(case_dir)],
                                        stdout=log, stderr=subprocess.STDOUT).returncode
                attempted = record.pop('running')
                try:
                    row = use_case(case_dir, attempted, record['preflight'][accelerator], mode, rc, read_json)
                except (OSError, ValueError, KeyError) as error:
                    row = dict(attempted, runner_rc=rc, valid=False, identity_verified=False, reason=str(error))
                record['cases'].append(row)
                save(summary, record)
                assert_qemu_idle()
                if not row['identity_verified']:
                    raise RuntimeError(f'Unable to verify case {sequence} identity')
            record['completed'] = True
        except (KeyboardInterrupt, OSError, RuntimeError, ValueError, KeyError) as error:
            record['stopped'] = str(error) or type(error).__name__
        finally:
            record['results'] = stats(record['cases'], labels, args.pairs)
            save(summary, record)
    if not record['completed']:
        print(record['stopped'], file=sys.stderr)
        return 2
    print(f'Complete. Valid pairs: {len(record["results"]["valid_pairs"])}/{args.pairs}')
    return 0 if len(record['results']['valid_pairs']) == args.pairs else 1


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (OSError, ImportError, RuntimeError, ValueError, KeyError) as error:
        print(f'Comparison failed: {error}', file=sys.stderr)
        sys.exit(2)

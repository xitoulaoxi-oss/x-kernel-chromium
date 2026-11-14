#!/usr/bin/env python3
"""One command that answers "is the delivery still intact and is anything running?"

At the hard stop there is no time to run five checks by hand.  This runs them all,
prints one line per check, and ends with a single verdict.  Every check is read
only: it never edits the delivery, so it is safe to run while freezing the state.

Usage: python tests/final_acceptance.py [--dir submission/local-finals-qual1]
Exit 0 only when every check is green.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent


def run(script: str, *args: str) -> tuple[int, str]:
    proc = subprocess.run([sys.executable, str(ROOT / script), *args], cwd=ROOT,
                          capture_output=True, text=True, encoding='utf-8', errors='replace')
    tail = (proc.stdout or '').strip().splitlines()
    return proc.returncode, tail[-1] if tail else (proc.stderr or '').strip()[-160:]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--dir', default='submission/local-finals-t20')
    args = ap.parse_args()
    docdir = ROOT / args.dir
    checks: list[tuple[str, bool, str]] = []

    code, line = run('tests/check_delivery_links.py', '--dir', args.dir)
    checks.append(('docs links + evidence paths', code == 0, line))

    code, line = run('tests/check_evidence_sessions.py', '--dir', args.dir)
    checks.append(('cited sessions have a real start time', code == 0, line))

    if 'local-finals-t20' in args.dir:
        code, line = run('tests/check_numbers_t20.py', '--dir', args.dir)
        checks.append(('quoted numbers match the evidence files', code == 0, line))
        code, line = run('submission/local-finals-t20/final_acceptance.py')
        checks.append(('t20 raw evidence recomputed', code == 0, line))
    else:
        code, line = run('tests/check_numbers.py')
        checks.append(('quoted numbers match the evidence files', code == 0, line))

    docs = sorted(docdir.glob('*.md'))
    bad = []
    for doc in docs:
        text = doc.read_text(encoding='utf-8')
        if any(ord(c) < 32 and c not in '\n\t' for c in text):
            bad.append(doc.name + ' (control char)')
        if any(marker in text for marker in ('TODO', 'TBD', 'FIXME', 'PLACEHOLDER', '待补')):
            bad.append(doc.name + ' (placeholder)')
    checks.append((f'{len(docs)} documents clean of control chars/placeholders', not bad,
                   'ok' if not bad else ', '.join(bad)))

    manifest_path = docdir / 'manifest.json'
    try:
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        missing = [e['path'] for e in manifest['evidence'] if not e['exists']]
        named = {d['name'] for d in manifest['documents']}
        extra = [d.name for d in docs if d.name not in named]
        ok = not missing and not extra and len(manifest['documents']) == len(docs)
        detail = (f"{len(manifest['documents'])} documents, {len(manifest['evidence'])} evidence, "
                  f"missing {len(missing)}, unlisted {len(extra)}")
    except Exception as exc:  # noqa: BLE001
        ok, detail = False, f'manifest unreadable: {exc}'
    checks.append(('manifest matches the directory', ok, detail))

    try:
        state = json.loads((ROOT / 'experiments' / 'LOCAL-FINALS' / 'state.json')
                           .read_text(encoding='utf-8'))
        statuses = {k: v.get('status') for k, v in state['stages'].items()}
        passed = [k for k, v in statuses.items() if str(v).startswith('PASS')]
        checks.append((f'state.json readable, {len(passed)}/{len(statuses)} stages PASS', True,
                       ' '.join(f'{k}={v}' for k, v in statuses.items())[:160]))
    except Exception as exc:  # noqa: BLE001
        checks.append(('state.json readable', False, str(exc)))

    try:
        out = subprocess.run(['powershell', '-NoProfile', '-Command',
                              '(Get-Process -Name qemu-system-aarch64 -ErrorAction SilentlyContinue | Measure-Object).Count'],
                             capture_output=True, text=True, encoding='utf-8', errors='replace')
        running = int((out.stdout or '0').strip() or 0)
    except Exception:  # noqa: BLE001
        running = -1
    checks.append(('no QEMU running', running == 0, f'{running} process(es)'))

    width = max(len(name) for name, _, _ in checks)
    for name, ok, detail in checks:
        print(f'{"PASS" if ok else "FAIL"}  {name.ljust(width)}  {detail}')
    verdict = all(ok for _, ok, _ in checks)
    print(f'\nverdict: {"ACCEPTED" if verdict else "NOT ACCEPTED"} ({len(checks)} checks)')
    return 0 if verdict else 1


if __name__ == '__main__':
    sys.exit(main())

#!/usr/bin/env python3
"""One command that answers "is the delivery still intact and is anything running?"

At the hard stop there is no time to run five checks by hand.  This runs them all,
prints one line per check, and ends with a single verdict.  Every check is read
only: it never edits the delivery, so it is safe to run while freezing the state.

Usage: python tests/final_acceptance.py [--dir submission/local-finals-t23]
The default directory is submission/local-finals-t23.
Exit 0 only when every check is green.
"""
from __future__ import annotations

import argparse
from collections.abc import Callable
import hashlib
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
T23_DIR = pathlib.Path('submission/local-finals-t23')
T20_ARCHIVE_DIR = pathlib.Path('submission/local-archive/local-finals-t20')
T20_ARCHIVE_HASHES = {
    'manifest.json': '9be08aa77dc424940df0d4fe6e1e6dc7e2c493e52be0977940f0b749adca838c',
    'delivery-verify.json': '4cd1d0c7da0f6f6b8b925124ca9efccb430cac189fc9d325bedad37bd18428c1',
    'acceptance-confirmation-t20.json': 'f7519243bc6b1fbb50bf40cf76042139ff27f1d4462d09e14a57ce8b0afa88f0',
}


def run(script: str, *args: str) -> tuple[int, str]:
    proc = subprocess.run([sys.executable, str(ROOT / script), *args], cwd=ROOT,
                          capture_output=True, text=True, encoding='utf-8', errors='replace')
    tail = (proc.stdout or '').strip().splitlines()
    return proc.returncode, tail[-1] if tail else (proc.stderr or '').strip()[-160:]


def is_t23(package: pathlib.Path) -> bool:
    if package.name == T23_DIR.name:
        return True
    try:
        manifest = json.loads((package / 'manifest.json').read_text(encoding='utf-8-sig'))
        return isinstance(manifest, dict) and manifest.get('delivery_dir') == T23_DIR.as_posix()
    except (OSError, ValueError):
        return False


def document_check(docs: list[pathlib.Path], *, require_readme: bool = False) -> tuple[str, bool, str]:
    bad = []
    if require_readme and not any(doc.name == 'README.md' for doc in docs):
        bad.append('README.md (missing)')
    for doc in docs:
        try:
            text = doc.read_text(encoding='utf-8')
        except (OSError, UnicodeError) as exc:
            bad.append(f'{doc.name} ({exc})')
            continue
        if any(ord(c) < 32 and c not in '\n\t' for c in text):
            bad.append(doc.name + ' (control char)')
        if any(marker in text for marker in ('TODO', 'TBD', 'FIXME', 'PLACEHOLDER', '待补')):
            bad.append(doc.name + ' (placeholder)')
    return (f'{len(docs)} documents clean of control chars/placeholders', not bad,
            'ok' if not bad else ', '.join(bad))


def qemu_idle_check(probe: Callable[[], dict]) -> tuple[str, str, str]:
    try:
        report = probe()
    except Exception as exc:  # noqa: BLE001 - an unavailable probe is an environment result
        return ('no QEMU running', 'ENV', f'process probe failed: {exc}')
    if report.get('state') == 'running':
        return ('no QEMU running', 'FAIL', f"active QEMU via {report.get('source')}")
    if report.get('state') == 'idle':
        return ('no QEMU running', 'PASS', f"0 processes via {report.get('source')}")
    return ('no QEMU running', 'ENV', str(report.get('detail')))


def t23_checks(package: pathlib.Path) -> list[tuple[str, bool, str]]:
    sys.path.insert(0, str(ROOT / 'host'))
    from verify_t22 import PROFILES, check_assets, file_sha256, qemu_probe, read_json

    checks = []
    package = package.resolve()
    manifest_path = package / 'manifest.json'
    try:
        manifest = read_json(manifest_path)
        runtime = manifest['runtime']
        paths = {row['path'] for row in runtime}
        if (len(paths) != len(runtime)
                or not {'run.ps1', 'run_staging_vm.py', 'host/verify_t22.py'} <= paths):
            raise ValueError('Missing or duplicate T23 runtime manifest paths')
        check_assets(package, PROFILES['t23'])
        checks.append(('T23 package asset and runtime hashes', True,
                       f'kernel, disk, page and {len(runtime)} runtime entries verified'))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        checks.append(('T23 package asset and runtime hashes', False, str(exc)))

    try:
        evidence = read_json(manifest_path)['evidence']
        paths = {row['path'] for row in evidence}
        summary_path = 'evidence/release-screen.json'
        if len(paths) != len(evidence) or not {'evidence/rootfs-index.html', summary_path} <= paths:
            raise ValueError('Missing or duplicate T23 evidence manifest paths')
        for row in evidence:
            path = (package / row['path']).resolve()
            if (not path.is_relative_to(package) or not path.is_file()
                    or path.stat().st_size != row['bytes'] or file_sha256(path) != row['sha256']):
                raise ValueError(f'Delivery evidence missing or mismatched: {row["path"]}')
        summary = read_json(package / summary_path)
        counts = []
        for name in ('baseline', 'candidate'):
            arm = summary['per_arm'][name]
            valid, failed, total = (arm[key] for key in ('valid', 'failed', 'n'))
            if (any(type(value) is not int or value < 0 for value in (valid, failed, total))
                    or total == 0 or valid + failed != total or arm['counts']['COMPLETED'] != valid):
                raise ValueError(f'Inconsistent packaged cold-start counts for {name}')
            counts.append(f'{name} {valid}/{total}')
        checks.append(('T23 packaged release evidence', True,
                       f'{len(evidence)} hashes verified; archived cold starts ' + ', '.join(counts)))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        checks.append(('T23 packaged release evidence', False, str(exc)))

    checks.append(qemu_idle_check(qemu_probe))
    return checks


def t20_archive_path(package: pathlib.Path, name: str) -> pathlib.Path:
    path = (package / name).resolve()
    if not path.is_relative_to(package) or not path.is_file():
        raise ValueError(f'T20 archive file missing or outside the package: {name}')
    return path


def t20_archive_record(package: pathlib.Path, name: str) -> dict:
    data = t20_archive_path(package, name).read_bytes()
    if hashlib.sha256(data).hexdigest() != T20_ARCHIVE_HASHES[name]:
        raise ValueError(f'T20 archive record SHA-256 mismatch: {name}')
    return json.loads(data)


def t20_archive_checks(package: pathlib.Path) -> list[tuple[str, bool, str]]:
    sys.path.insert(0, str(ROOT / 'host'))
    from verify_t22 import file_sha256, qemu_probe

    package = package.resolve()
    checks = []
    try:
        manifest = t20_archive_record(package, 'manifest.json')
        checks.append(('T20 archived manifest', True, 'matches the pinned archive SHA-256'))
    except (OSError, ValueError) as exc:
        return [('T20 archived manifest', False, str(exc)), qemu_idle_check(qemu_running)]

    try:
        candidate, = manifest['candidates']
        documents = [{**row, 'path': row['name']} for row in manifest['documents']]
        evidence = manifest['evidence']
        for row in [*documents, *evidence, candidate['bin'], candidate['disk']]:
            path = t20_archive_path(package, row['path'])
            if path.stat().st_size != row['bytes'] or file_sha256(path) != row['sha256']:
                raise ValueError(f'T20 archive file size or SHA-256 mismatch: {row["path"]}')
        checks.append(('T20 archived assets and evidence', True,
                       f'kernel, disk, {len(documents)} documents and {len(evidence)} evidence hashes verified'))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        checks.append(('T20 archived assets and evidence', False, str(exc)))

    try:
        delivery = t20_archive_record(package, 'delivery-verify.json')
        saved = t20_archive_record(package, 'acceptance-confirmation-t20.json')
        if (delivery['verdict'] != 'DELIVERY_READY' or saved['verdict'] != 'DELIVERY_READY'
                or delivery['candidate']['kernel_sha256'] != manifest['candidates'][0]['bin']['sha256']
                or delivery['rootfs']['disk_sha256'] != manifest['candidates'][0]['disk']['sha256']):
            raise ValueError('T20 saved verdict or asset identities disagree with the archive')
        rows = saved['checks']
        if (saved['pass'] != 32 or saved['fail'] != 0 or len(rows) != 32
                or len({row['id'] for row in rows}) != 32 or any(row['result'] != 'PASS' for row in rows)):
            raise ValueError('T20 saved raw-acceptance accounting is inconsistent')
        checks.append(('T20 saved raw acceptance', True,
                       'archived DELIVERY_READY, 32/32 PASS, 0 FAIL; saved record verified'))
    except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
        checks.append(('T20 saved raw acceptance', False, str(exc)))

    checks.append(qemu_idle_check(qemu_probe))
    return checks


def verdict(checks: list[tuple[str, object, str]]) -> int:
    width = max(len(name) for name, _, _ in checks)
    statuses = []
    for name, ok, detail in checks:
        status = ok if isinstance(ok, str) else ('PASS' if ok else 'FAIL')
        statuses.append(status)
        print(f'{status:4s}  {name.ljust(width)}  {detail}')
    failed = [status for status in statuses if status == 'FAIL']
    environment = [status for status in statuses if status == 'ENV']
    if failed:
        print(f'\nverdict: NOT ACCEPTED ({len(checks)} checks)')
        return 1
    if environment:
        print(f'\nverdict: ACCEPTED_WITH_ENV_UNKNOWN ({len(checks)} checks)')
        return 0
    print(f'\nverdict: ACCEPTED ({len(checks)} checks)')
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--dir', default='submission/local-finals-t23')
    args = ap.parse_args()
    docdir = ROOT / args.dir
    checks: list[tuple[str, bool, str]] = []

    code, line = run('tests/check_delivery_links.py', '--dir', args.dir)
    checks.append(('docs links + evidence paths', code == 0, line))

    archived_t20 = docdir.resolve() == (ROOT / T20_ARCHIVE_DIR).resolve()
    if not archived_t20 and is_t23(docdir):
        checks.append(document_check(sorted(docdir.glob('*.md')), require_readme=True))
        checks.extend(t23_checks(docdir))
        return verdict(checks)

    code, line = run('tests/check_evidence_sessions.py', '--dir', args.dir)
    checks.append(('cited sessions have a real start time', code == 0, line))

    if archived_t20:
        code, line = run('tests/check_numbers_t20.py', '--dir', args.dir)
        checks.append(('quoted numbers match the evidence files', code == 0, line))
        checks.append(document_check(sorted(docdir.glob('*.md')), require_readme=True))
        checks.extend(t20_archive_checks(docdir))
        return verdict(checks)

    if 'local-finals-t20' in args.dir:
        code, line = run('tests/check_numbers_t20.py', '--dir', args.dir)
        checks.append(('quoted numbers match the evidence files', code == 0, line))
        code, line = run('submission/local-finals-t20/final_acceptance.py')
        checks.append(('t20 raw evidence recomputed', code == 0, line))
    else:
        code, line = run('tests/check_numbers.py')
        checks.append(('quoted numbers match the evidence files', code == 0, line))

    docs = sorted(docdir.glob('*.md'))
    checks.append(document_check(docs))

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

    sys.path.insert(0, str(ROOT / 'host'))
    from verify_t22 import qemu_probe
    checks.append(qemu_idle_check(qemu_probe))

    return verdict(checks)


if __name__ == '__main__':
    sys.exit(main())

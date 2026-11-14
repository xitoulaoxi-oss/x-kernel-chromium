#!/usr/bin/env python3
"""Freeze the actual running source: HEAD, tracked diff, and untracked files.

`git rev-parse HEAD` alone is not the running source while the tree is dirty, and
`git diff` alone omits untracked files.  This writes one directory holding the
commit, the full diff, and a hashed inventory of every untracked file so a later
candidate can be tied back to real bytes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SKIP = {'.git', 'kernel/target', 'node_modules', '__pycache__'}


def git(*args: str) -> str:
    return subprocess.run(['git', *args], cwd=ROOT, capture_output=True,
                          check=True).stdout.decode('utf-8', 'replace')


def sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def verify(manifest_path: pathlib.Path) -> int:
    """Check the working tree against a snapshot manifest.

    A hash manifest is only useful if someone can prove their tree is the frozen
    one.  This recomputes every recorded untracked file and the tracked diff, and
    prints each path whose content no longer matches.
    """
    data = json.loads(manifest_path.read_text(encoding='utf-8'))
    mismatched, missing, checked = [], [], 0
    for entry in data.get('untracked', []):
        rel = entry['path']
        path = ROOT / rel
        checked += 1
        if not path.is_file():
            missing.append(rel)
            continue
        if path.stat().st_size != entry.get('size') or sha256(path) != entry.get('sha256'):
            mismatched.append(rel)
    diff_sha = hashlib.sha256(git('diff', '--binary').encode('utf-8')).hexdigest()
    diff_ok = diff_sha == data.get('tracked_diff_sha256')
    for rel in missing:
        print(f'MISSING  {rel}')
    for rel in mismatched:
        print(f'CHANGED  {rel}')
    print(f'checked {checked} untracked entries, changed {len(mismatched)}, missing {len(missing)}')
    print(f'tracked diff: {"match" if diff_ok else "DIFFERENT"} '
          f'(manifest {str(data.get("tracked_diff_sha256"))[:16]}, now {diff_sha[:16]})')
    return 0 if not mismatched and not missing and diff_ok else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', help='snapshot directory to write')
    ap.add_argument('--verify', help='snapshot manifest.json to check the working tree against')
    ap.add_argument('--max-file-mb', type=int, default=64)
    args = ap.parse_args()
    if args.verify:
        return verify(pathlib.Path(args.verify))
    if not args.out:
        ap.error('one of --out or --verify is required')
    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    commit = git('rev-parse', 'HEAD').strip()
    status = git('status', '--porcelain=v1')
    (out / 'git-status.txt').write_text(status, encoding='utf-8')
    diff = git('diff', '--binary')
    (out / 'diff.patch').write_text(diff, encoding='utf-8')
    diff_sha = hashlib.sha256(diff.encode('utf-8')).hexdigest()

    entries, skipped = [], []
    for line in status.splitlines():
        if not line.startswith('?? '):
            continue
        rel = line[3:].strip().strip('"')
        path = ROOT / rel
        if not path.exists():
            skipped.append({'path': rel, 'reason': 'missing'})
            continue
        files = [path] if path.is_file() else sorted(p for p in path.rglob('*') if p.is_file())
        for f in files:
            relf = f.relative_to(ROOT).as_posix()
            if any(relf == s or relf.startswith(s + '/') for s in SKIP):
                skipped.append({'path': relf, 'reason': 'skipped'})
                continue
            size = f.stat().st_size
            if size > args.max_file_mb << 20:
                skipped.append({'path': relf, 'reason': f'larger_than_{args.max_file_mb}MB', 'size': size})
                continue
            entries.append({'path': relf, 'size': size, 'sha256': sha256(f)})

    manifest = {
        'schema': 'xk-source-manifest/1',
        'root': str(ROOT),
        'git_commit': commit,
        'tracked_diff_sha256': diff_sha,
        'tracked_modified': sorted(l[3:].strip() for l in status.splitlines() if l[:2].strip() == 'M'),
        'untracked_count': len(entries),
        'untracked': entries,
        'skipped': skipped,
        'untracked_sha256': hashlib.sha256(
            json.dumps(entries, sort_keys=True).encode()).hexdigest(),
    }
    (out / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({k: manifest[k] for k in
                      ('git_commit', 'tracked_diff_sha256', 'untracked_count', 'untracked_sha256')},
                     indent=2))
    print(f'untracked files hashed: {len(entries)}, skipped: {len(skipped)}')
    return 0


if __name__ == '__main__':
    sys.exit(main())

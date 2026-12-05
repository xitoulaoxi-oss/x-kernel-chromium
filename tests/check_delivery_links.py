#!/usr/bin/env python3
"""Check that every Markdown link in the release documents resolves.

The release root is the repository root.  A link that resolves outside the root
is reported separately from a missing link; both fail the check.  Git-ignored
and untracked targets are counted for the delivery inventory but do not fail:
the complete local package may include them, while the source tree is an
allow-list.  Bare paths are deliberately not treated as links; historical notes
mention old paths that must stay as written.

Usage:
  python tests/check_delivery_links.py --dir submission/local-finals-t23
  python tests/check_delivery_links.py --dir ... --docs OVERVIEW-20261111.md,README.md
Exit 0 only when missing == 0 and outside_release == 0.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import subprocess
from urllib.parse import unquote

ROOT = pathlib.Path(__file__).resolve().parent.parent
LINK = re.compile(r'\[[^\]]*\]\((<[^>\r\n]+>|(?:[^()\r\n]|\([^()\r\n]*\))+)\)')
PUBLIC_DOCS = (
    'OVERVIEW-20261111.md',
    'STATE.md',
    'README.md',
    'submission/README.md',
    'docs/performance.md',
    'docs/verification.md',
    'docs/t23-linux-kvm.md',
    'docs/20261111/README.md',
    'docs/t23-current-numbers.md',
    'docs/t23-material-index.md',
    'docs/t23-renderer-memory-webgl.md',
    'docs/t23-crash-and-first-key.md',
)


def tracked_files() -> set[str]:
    try:
        result = subprocess.run(['git', 'ls-files'], cwd=ROOT, capture_output=True, text=True,
                                encoding='utf-8', errors='replace', check=False)
        return set(result.stdout.splitlines()) if result.returncode == 0 else set()
    except OSError:
        return set()


def ignored_files(paths: list[str]) -> set[str]:
    if not paths:
        return set()
    try:
        result = subprocess.run(['git', 'check-ignore', '--stdin', '-z'], cwd=ROOT,
                                input=('\0'.join(paths) + '\0').encode('utf-8'),
                                capture_output=True, check=False)
        return {part.decode('utf-8', errors='replace') for part in result.stdout.split(b'\0') if part}
    except OSError:
        return set()


def external_index() -> set[str]:
    names = set()
    for rel in ('delivery-20261123/external-assets.json', 'delivery-20261123/external-assets.sha256'):
        path = ROOT.parent / rel
        if not path.is_file():
            continue
        for line in path.read_text(encoding='utf-8', errors='replace').splitlines():
            for token in re.split(r'[\s"\',]+', line):
                if token and ('.' in token or '/' in token):
                    names.add(token.strip('./'))
    return names


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--dir', default='submission/local-finals-t23')
    parser.add_argument('--docs', default='', help='comma-separated extra documents relative to the root')
    parser.add_argument('--include-public', action='store_true', default=None,
                        help='check the public documents as well (default for a T23 delivery)')
    parser.add_argument('--bare', action='store_true', help='also check bare evidence paths (legacy mode)')
    args = parser.parse_args()

    package = (ROOT / args.dir) if not pathlib.Path(args.dir).is_absolute() else pathlib.Path(args.dir)
    if not package.is_dir():
        raise SystemExit(f'no such directory: {package}')
    docs = sorted(package.glob('*.md'))
    include_public = args.include_public
    if include_public is None:
        include_public = package.name.startswith('local-finals-t23')
    if include_public:
        docs += [ROOT / rel for rel in PUBLIC_DOCS if (ROOT / rel).is_file()]
    if args.docs:
        docs += [(ROOT / rel) if not pathlib.Path(rel).is_absolute() else pathlib.Path(rel)
                 for rel in args.docs.split(',') if rel.strip()]
    unique = []
    seen = set()
    for doc in docs:
        resolved = doc.resolve()
        if resolved not in seen:
            seen.add(resolved)
            unique.append(doc)

    missing, outside_release, outside_package, checked = [], [], [], 0
    resolved_targets: dict[str, pathlib.Path] = {}

    def release_root(doc: pathlib.Path) -> pathlib.Path:
        for root in (ROOT, package.parent):
            try:
                doc.resolve().relative_to(root.resolve())
                return root.resolve()
            except ValueError:
                continue
        return doc.resolve().parent

    def label(doc: pathlib.Path, root: pathlib.Path) -> str:
        try:
            return doc.resolve().relative_to(root).as_posix()
        except ValueError:
            return doc.name

    for doc in unique:
        text = doc.read_text(encoding='utf-8')
        doc_root = release_root(doc)
        for raw in LINK.findall(text):
            target = unquote(raw.strip().removeprefix('<').removesuffix('>').split('#', 1)[0])
            if not target or target.startswith(('http://', 'https://', 'mailto:')):
                continue
            checked += 1
            path = (doc.parent / target).resolve() if not target.startswith('/') else (doc_root / target.lstrip('/')).resolve()
            resolved_targets[target] = path
            try:
                path.relative_to(doc_root)
            except ValueError:
                outside_release.append((label(doc, doc_root), target))
                continue
            try:
                doc.resolve().relative_to(package.resolve())
            except ValueError:
                pass
            else:
                try:
                    path.relative_to(package.resolve())
                except ValueError:
                    outside_package.append((label(doc, doc_root), target))
            if not path.exists() and not args.bare:
                # A missing target that is a declared external asset is reported
                # by the external-assets inventory, not by this link check.
                if path.name not in external_index() and target not in external_index():
                    missing.append((doc.relative_to(ROOT).as_posix(), target))
            elif args.bare and not path.exists():
                if path.name not in external_index() and target not in external_index():
                    missing.append((doc.relative_to(ROOT).as_posix(), target))

    rel_targets = []
    for target, path in resolved_targets.items():
        try:
            rel_targets.append(path.relative_to(ROOT.resolve()).as_posix())
        except ValueError:
            continue
    tracked = tracked_files()
    ignored = ignored_files(rel_targets)
    untracked = sorted(set(rel_targets) - tracked - ignored)
    ignored_count = len([rel for rel in rel_targets if rel in ignored])

    for doc, target in missing:
        print(f'MISSING {doc}: {target}')
    for doc, target in outside_release:
        print(f'OUTSIDE_RELEASE {doc}: {target}')
    print(f'checked {checked} references; missing {len(missing)}; outside_release {len(outside_release)}; '
          f'outside_package {len(outside_package)}; ignored {ignored_count}; untracked {len(untracked)}; '
          f'documents {len(unique)}')
    return 0 if not missing and not outside_release else 1


if __name__ == '__main__':
    raise SystemExit(main())

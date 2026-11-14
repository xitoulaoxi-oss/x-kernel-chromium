#!/usr/bin/env python3
"""Check that every link and evidence path in the delivery docs exists.

The delivery is a set of Markdown files that point at evidence elsewhere in the
repository.  A renamed run directory silently turns those pointers into lies, so
this walks the docs, extracts Markdown links and bare `experiments/...` /
`evidence/...` paths, and resolves each against the repository root.

Usage: python tests/check_delivery_links.py [--dir submission/local-finals-qual1]
Exit 0 only when every reference resolves.
"""
from __future__ import annotations

import argparse
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
LINK = re.compile(r'\[[^\]]*\]\(([^)]+)\)')
BARE = re.compile(r'(?<![\w/`(])((?:experiments|evidence|artifacts|tests|host|guest|pages|kernel)/[A-Za-z0-9_./\-]+)')


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--dir', default='submission/local-finals-qual1')
    args = ap.parse_args()
    docdir = (ROOT / args.dir) if not pathlib.Path(args.dir).is_absolute() else pathlib.Path(args.dir)
    if not docdir.is_dir():
        raise SystemExit(f'no such directory: {docdir}')

    missing, checked = [], 0
    for md in sorted(docdir.glob('*.md')):
        text = md.read_text(encoding='utf-8')
        for raw in LINK.findall(text):
            target = raw.split('#')[0].strip()
            if not target or target.startswith(('http://', 'https://', 'mailto:')):
                continue
            checked += 1
            path = (docdir / target) if not target.startswith(('/', 'experiments', 'evidence', 'artifacts',
                                                              'tests', 'host', 'guest', 'pages', 'kernel')) \
                else (ROOT / target.lstrip('/'))
            if not path.exists():
                missing.append((md.name, 'link', raw))
        for raw in BARE.findall(text):
            target = raw.rstrip('.,;:)`')
            checked += 1
            if not (ROOT / target).exists():
                missing.append((md.name, 'path', target))

    for name, kind, target in missing:
        print(f'MISSING {kind:5s} {name}: {target}')
    print(f'checked {checked} references, missing {len(missing)}')
    return 0 if not missing else 1


if __name__ == '__main__':
    sys.exit(main())

#!/usr/bin/env python3
"""Check every evidence session cited by the delivery has a real start time.

The documents cite directories like `experiments/FINALS-RUNS/<label>/...`.  A label
is not a clock, so the start time must come from `run-index.json`.  This walks the
delivery docs, collects the cited labels, and reports any label that is missing
from the index - a citation whose time cannot be established is not evidence you
can order against other runs.

Usage: python tests/check_evidence_sessions.py [--dir submission/local-finals-qual1]
Exit 0 only when every cited label is indexed.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
LABEL = re.compile(r'FINALS-RUNS[/\\]([0-9]{8}T[0-9]{4,6}Z)')


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--dir', default='submission/local-finals-qual1')
    args = ap.parse_args()
    docdir = ROOT / args.dir if not pathlib.Path(args.dir).is_absolute() else pathlib.Path(args.dir)

    cited = {}
    for md in sorted(docdir.glob('*.md')):
        for label in LABEL.findall(md.read_text(encoding='utf-8')):
            cited.setdefault(label, set()).add(md.name)

    index = json.loads((ROOT / 'experiments' / 'LOCAL-FINALS' / 'run-index.json')
                       .read_text(encoding='utf-8-sig'))
    by_label = {}
    for entry in index:
        by_label.setdefault(entry['label'], []).append(entry)

    missing = [label for label in sorted(cited) if label not in by_label]
    for label in sorted(cited):
        sessions = by_label.get(label)
        if sessions:
            first = min(s['started_utc'] for s in sessions)
            print(f'ok    {label}  sessions={len(sessions):2d} first_start={first[:19]}  in {",".join(sorted(cited[label]))}')
    for label in missing:
        print(f'MISS  {label}  cited by {",".join(sorted(cited[label]))}')
    print(f'cited labels {len(cited)}, indexed {len(cited) - len(missing)}, missing {len(missing)}')
    return 0 if not missing else 1


if __name__ == '__main__':
    sys.exit(main())

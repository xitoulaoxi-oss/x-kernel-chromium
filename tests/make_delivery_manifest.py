#!/usr/bin/env python3
"""Write the delivery manifest: documents, candidates and the evidence index.

The manifest is the "portable list" the task book asks for: someone who receives
only this directory can verify which documents, which binaries and which evidence
directories the conclusions rest on, without trusting the prose.

Usage: python tests/make_delivery_manifest.py [--dir submission/local-finals-qual1]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent

DOCS = ['README.md', 'REPORT.md', 'completion-matrix.md', 'reliability.md', 'performance.md',
        'optimization.md', 'rehearsal.md', 'diagnostics.md', 'startup-defect.md', 'demo.md',
        'candidates.md', 'FREEZE.md']

CANDIDATES = [
    ('qual1', 'artifacts/kernel-qual1.bin', 'artifacts/kernel-qual1.elf', 'artifacts/kernel-qual1.config',
     'fully measured qualification candidate: F2/F3/F4/perf/F8 all measured on it'),
    ('qual2', 'artifacts/kernel-qual2.bin', None, None,
     'qual1 + F1-D SIGSTOP fix; regression smoke PASS and F2 13/13 only'),
]

EVIDENCE = [
    ('F2 function chain (config C)', 'experiments/FINALS-RUNS/20261104T0630Z/f2-ipgpu/f2-verdict.json'),
    ('F3 20 first boots', 'experiments/FINALS-RUNS/20261104T0600Z/coldstart-20-ipgpu/summary.json'),
    ('F3 per-round acceptance audit', 'experiments/FINALS-RUNS/20261104T0600Z/coldstart-20-ipgpu/audit.json'),
    ('F4 30 min window (config C)', 'experiments/FINALS-RUNS/20261104T0640Z/stab30-ipgpu/result.json'),
    ('F4 30 min window (config A, for contrast)', 'experiments/FINALS-RUNS/20261103T2305Z/stab30/result.json'),
    ('stall capture with trace ring', 'experiments/FINALS-RUNS/20261104T0525Z/stall-trace4/T04/result.json'),
    ('epoll registration snapshot', 'experiments/FINALS-RUNS/20261103T215500Z/stall-recovery/N03/regsnap/result.json'),
    ('N03.3 association', 'experiments/FINALS-RUNS/20261104T0015Z/stall-trace/A01/n03.3-result.json'),
    ('F1-D SIGSTOP fix', 'experiments/FINALS-RUNS/20261104T0450Z/fix-sigstop/result.json'),
    ('F8 fault sessions', 'experiments/FINALS-RUNS/20261104T0350Z/f8d/result.json'),
    ('F8 leak probe (Chromium heap)', 'experiments/FINALS-RUNS/20261104T0745Z/leak-probe2/result.json'),
    ('perf report (config A)', 'evidence/reports/perf-report-qual1.json'),
    ('perf report (config C)', 'evidence/reports/perf-report-qual1c.json'),
    ('four metrics (config C)', 'evidence/reports/four-metrics-qual1c.json'),
    ('clean-source build rehearsal', 'experiments/FINALS-RUNS/20261104T0230Z/rehearse-clean-nogpu/console.log'),
    ('source snapshot (takeover, F0)', 'experiments/LOCAL-FINALS/snapshot/20261103T2140Z-source/manifest.json'),
    ('source snapshot (final, includes F1-D)', 'experiments/LOCAL-FINALS/snapshot/20261104T0800Z-source-final/manifest.json'),
    ('single long-term state', 'experiments/LOCAL-FINALS/state.json'),
    ('resume point', 'experiments/LOCAL-FINALS/handoff.md'),
]


def sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--dir', default='submission/local-finals-qual1')
    args = ap.parse_args()
    docdir = (ROOT / args.dir) if not pathlib.Path(args.dir).is_absolute() else pathlib.Path(args.dir)

    docs = []
    for name in DOCS:
        p = docdir / name
        if not p.exists():
            print(f'missing document: {name}', file=sys.stderr)
            return 1
        docs.append({'name': name, 'bytes': p.stat().st_size, 'sha256': sha256(p)})

    candidates = []
    for cid, binp, elfp, cfgp, note in CANDIDATES:
        entry = {'id': cid, 'note': note}
        for key, rel in (('bin', binp), ('elf', elfp), ('config', cfgp)):
            if not rel:
                continue
            p = ROOT / rel
            entry[key] = {'path': rel, 'sha256': sha256(p) if p.exists() else None,
                          'bytes': p.stat().st_size if p.exists() else None}
        candidates.append(entry)

    evidence = [{'what': what, 'path': rel, 'exists': (ROOT / rel).exists()} for what, rel in EVIDENCE]

    manifest = {
        'schema': 'xk-local-finals-delivery/1',
        'generated_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        'delivery_dir': str(docdir.relative_to(ROOT)) if docdir.is_relative_to(ROOT) else str(docdir),
        'package_index': {
            'path': 'submission/README.md',
            'sha256': sha256(ROOT / 'submission' / 'README.md') if (ROOT / 'submission' / 'README.md').exists() else None,
            'note': 'one-screen index for someone who opens submission/ first; points at the documents below',
        },
        'launch_config': 'C: --in-process-gpu (guest/x4-win1-ipgpu.sh for first boots, '
                         'guest/x7-interaction-ipgpu.sh for the F2 chain)',
        'documents': docs,
        'candidates': candidates,
        'evidence': evidence,
        'missing_evidence': [e['path'] for e in evidence if not e['exists']],
        'qemu': '11.0.92, pure TCG, -M virt -cpu cortex-a72 -m 4G -smp 4, -snapshot',
        'host': 'Windows 10 Pro 26H2 26300.9711, Ryzen 7 5700X, 32 GB',
    }
    out = docdir / 'manifest.json'
    out.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'wrote {out}: {len(docs)} documents, {len(candidates)} candidates, '
          f'{len(evidence)} evidence entries, missing {len(manifest["missing_evidence"])}')
    for m in manifest['missing_evidence']:
        print('  MISSING', m)
    return 0 if not manifest['missing_evidence'] else 1


if __name__ == '__main__':
    sys.exit(main())

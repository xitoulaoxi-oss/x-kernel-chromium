"""Check numeric claims in the task book 20 delivery against raw evidence."""
from __future__ import annotations
import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--dir', default='submission/local-archive/local-finals-t20')
    args = ap.parse_args()
    docdir = ROOT / args.dir
    texts = {p.name: p.read_text(encoding='utf-8') for p in docdir.glob('*.md')}
    joined = ' '.join(texts.values())
    ev = docdir / 'evidence'

    def load(name):
        return json.loads((ev / name).read_text(encoding='utf-8-sig'))

    f2 = load('f2-verdict.json')
    sl = load('stability-load.json')
    cold = load('cold-start-20.json')
    opt = load('optimization-official-preload.json')
    four = load('four-metrics.json')
    shut = load('staging-shutdown.json')
    score = load('score.json')
    estimates = [v['estimate'] for v in score['breakdown'].values()]
    score_min = sum(v if isinstance(v, int) else v[0] for v in estimates)
    score_max = sum(v if isinstance(v, int) else v[1] for v in estimates)
    declared = score['local_evidence_coverage']
    score_range = f"{score_min}-{score_max}/65"
    checks = [
        ('F2 14/14', f"{f2['passed']}/{f2['total']}", f"{f2['passed']}/{f2['total']}" in joined),
        ('F4 10/10', '10/10', '10/10' in joined and sl['loads']['scheduled'] == 10 and sl['loads']['completed'] == 10),
        ('cold start 20/20', '20/20', '20/20' in joined and cold['valid_cold_starts'] == 20),
        ('F4 hold 1800 s', '1800', '1800' in joined and sl['loads']['total_s'] >= 1800),
        ('staging shutdown <=5 s', f"{shut['shutdown_s']:.3f} s", f"{shut['shutdown_s']:.3f} s" in joined),
        ('page load delta', '-14.12%', '-14.12%' in joined and
         opt['comparisons']['first_runnable_before_vs_current_candidate_preload']['relative_change_pct']['page_load_ms'] == -14.12),
        ('5% band only', '5%', '5%' in joined and opt['tier_15_percent_met'] is False),
        ('score range and arithmetic', score_range,
         (score_range in joined or score_range.replace('-', '–') in joined) and
         declared['min'] == score_min and declared['max'] == score_max and
         declared['denominator'] == 65),
        ('four metric medians', str(four['verdict']), four['verdict'] in ('FORMAL_MEASUREMENT_COMPLETE', 'FORMAL_BATCH_COMPLETE')),
    ]
    for name, value, ok in checks:
        print(f"{'OK  ' if ok else 'MISS'} {name:26s} {value}")
    print('all consistent:', all(x[2] for x in checks))
    return 0 if all(x[2] for x in checks) else 1


if __name__ == '__main__':
    sys.exit(main())

import json
import pathlib

ROOT = pathlib.Path('.').resolve()
DOCS = ROOT / 'submission' / 'local-finals-qual1'
texts = {p.name: p.read_text(encoding='utf-8') for p in DOCS.glob('*.md')}
joined = ' '.join(texts.values())


def where(needle):
    return [name for name, text in texts.items() if needle in text]


rows = []

# F3: elapsed range as printed in the summary, with the en dash the docs use.
summary = json.loads((ROOT / 'experiments/FINALS-RUNS/20261104T0600Z/coldstart-20-ipgpu/summary.json')
                     .read_text(encoding='utf-8'))
elapsed = [a['elapsed_s'] for a in summary['attempts'] if a.get('elapsed_s') is not None]
span = f'{min(elapsed):.2f}\u2013{max(elapsed):.2f}'
rows.append(('F3 elapsed range', span, span in joined, where(span)))

# F2 verdict counts.
verdict = json.loads((ROOT / 'experiments/FINALS-RUNS/20261104T0630Z/f2-ipgpu/f2-verdict.json')
                     .read_text(encoding='utf-8'))
token = f"{verdict['passed']}/{verdict['total']}"
rows.append(('F2 passed/total', token, token in joined, where(token)[:3]))

# F4 heartbeat span.
audit4 = json.loads((ROOT / 'experiments/FINALS-RUNS/20261104T0640Z/stab30-ipgpu/audit.json')
                    .read_text(encoding='utf-8'))
token = f"{audit4['heartbeat_span_s']} s"
rows.append(('F4 heartbeat span', str(audit4['heartbeat_span_s']), token in joined, where('1936')))

# F5 first frame: under metrics.first_frame_s.
metrics = json.loads((ROOT / 'evidence/reports/four-metrics-qual1c.json').read_text(encoding='utf-8'))
ff = metrics['metrics'].get('first_frame_s') or {}
median = (ff.get('summary') or {}).get('median')
token = f'{median:.2f}' if isinstance(median, (int, float)) else None
rows.append(('F5 first-frame median', str(median), bool(token and token in joined), where('50.08')[:3]))

# F8 leak numbers.
leak = json.loads((ROOT / 'experiments/FINALS-RUNS/20261104T0745Z/leak-probe2/leak-probe.json')
                  .read_text(encoding='utf-8'))
token = f"{leak['heap_mb_held']:.2f}"
rows.append(('F8 leak held value', token, token in joined, where('153.05')[:3]))

for name, value, ok, docs in rows:
    print(f"{'OK  ' if ok else 'MISS'} {name:22s} evidence={value:20s} docs={','.join(docs)}")
print('all consistent:', all(r[2] for r in rows))

#!/usr/bin/env python3
"""Turn a decoded XK_TRACE_RING into the last-events timeline at a stall.

The ring records a small scheduler/timer vocabulary per CPU (see
kernel/task/ktask/src/trace_ring.rs).  A stall is "everything blocked while some
timer should have fired", so the questions are narrow:

  * after the last TIMER_ARM on each CPU, did a TIMER_IRQ follow?
  * did an ENQUEUE happen without a following SCHEDULE (woken but not dispatched)?
  * does the trace end in IDLE_ENTER with nothing after it?

This prints facts plus the last events.  It does not decide the root cause.

Usage: python tests/ring_stall_summary.py <decoded.json> [--last 40]
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

KINDS = {
    1: 'INIT', 2: 'IDLE_ENTER', 3: 'IDLE_RETURN', 4: 'TIMER_ARM',
    5: 'TIMER_DISARM', 6: 'TIMER_IRQ', 7: 'IPI_SEND', 8: 'IPI_RECV',
    9: 'ENQUEUE', 10: 'SCHEDULE',
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('decoded')
    ap.add_argument('--last', type=int, default=40)
    args = ap.parse_args()
    doc = json.loads(pathlib.Path(args.decoded).read_text(encoding='utf-8'))
    cpus = doc.get('cpus') or []
    if not cpus:
        raise SystemExit('no cpus in decoded ring')

    everything = []
    per_cpu = []
    for cpu in cpus:
        entries = cpu.get('entries') or []
        for e in entries:
            e['name'] = KINDS.get(e['kind'], f'kind{e["kind"]}')
            everything.append(e)
        names = [e['name'] for e in entries]
        last_arm = max((e['ticks'] for e in entries if e['name'] == 'TIMER_ARM'), default=None)
        irq_after_arm = [e for e in entries
                         if e['name'] == 'TIMER_IRQ' and last_arm is not None and e['ticks'] >= last_arm]
        last_irq = max((e['ticks'] for e in entries if e['name'] == 'TIMER_IRQ'), default=None)
        enq_after_irq = [e for e in entries if e['name'] == 'ENQUEUE'
                         and last_irq is not None and e['ticks'] >= last_irq]
        sched_after_enq = [e for e in entries if e['name'] == 'SCHEDULE'
                           and enq_after_irq and e['ticks'] >= enq_after_irq[-1]['ticks']]
        per_cpu.append({
            'cpu': cpu['cpu'],
            'entries': len(entries),
            'retained_seq': cpu.get('retained_seq'),
            'dropped': cpu.get('dropped'),
            'writer_violations': cpu.get('writer_violations'),
            'counts': {n: names.count(n) for n in KINDS.values() if names.count(n)},
            'last_event': names[-1] if names else None,
            'last_arm_ticks': last_arm,
            'irq_after_last_arm': len(irq_after_arm),
            'enqueue_after_last_irq': len(enq_after_irq),
            'schedule_after_last_enqueue': len(sched_after_enq),
        })

    everything.sort(key=lambda e: (e['ticks'], e['seq']))
    base = everything[0]['ticks'] if everything else 0
    tail = everything[-args.last:]
    print(f"ring_ok={doc.get('ok')} severe={doc.get('severe')} entries={len(everything)}")
    print('per-cpu:')
    for c in per_cpu:
        print(f"  cpu{c['cpu']}: n={c['entries']} last={c['last_event']} "
              f"irq_after_arm={c['irq_after_last_arm']} enq_after_irq={c['enqueue_after_last_irq']} "
              f"schedule_after_enq={c['schedule_after_last_enqueue']} {c['counts']}")
    print(f"last {len(tail)} events (ticks relative to the oldest retained entry):")
    for e in tail:
        dt = (e['ticks'] - base)
        print(f"  +{dt:>10} ns? cpu{e['cpu']:<2} {e['name']:<12} arg0={e['arg0']} arg1={e['arg1']} seq={e['seq']}")
    out = {'ok': doc.get('ok'), 'severe': doc.get('severe'), 'per_cpu': per_cpu,
           'tail': [{k: e[k] for k in ('seq', 'ticks', 'name', 'cpu', 'arg0', 'arg1')} for e in tail]}
    path = pathlib.Path(args.decoded).with_suffix('.summary.json')
    path.write_text(json.dumps(out, indent=2) + '\n', encoding='utf-8')
    print(f'wrote {path}')
    return 0


if __name__ == '__main__':
    sys.exit(main())

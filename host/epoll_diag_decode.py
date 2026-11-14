#!/usr/bin/env python3
"""Read XK_EPOLL_DIAG from a frozen guest via QMP."""
from __future__ import annotations
import argparse, json, pathlib, re, struct, sys, hashlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from host.qmp_memory_export import Qmp  # noqa: E402

MAGIC = b'XKEPOL03'
HEADER = 64
SLOTS = 2048
WORDS = 9
ENTRY = WORDS * 8
KINDS = {1: 'ADD', 2: 'MOD', 3: 'DEL', 4: 'QUEUE', 5: 'WAKE', 6: 'CONSUME'}

REG_MAGIC = b'XKEPOL04'
REG_WORDS = 12
REG_STATES = {1: 'REGISTERED', 2: 'MODIFIED', 3: 'DELETED', 4: 'ROLLED_BACK', 5: 'REJECTED'}
# Live means the last committed control operation left the interest installed.
REG_LIVE_STATES = {'REGISTERED', 'MODIFIED'}


def read(q, addr, length):
    out = bytearray()
    while len(out) < length:
        n = min(4096, length - len(out))
        text = q.hmp(f'xp /{n}bx {hex(addr + len(out))}')
        chunk = bytes(int(m.group(1), 16) for m in re.finditer(r'0x([0-9a-fA-F]{2})', text or ''))
        if len(chunk) != n:
            raise RuntimeError(f'short read at {hex(addr + len(out))}: {len(chunk)}/{n}')
        out.extend(chunk)
    return bytes(out)


def decode_table(head, raw):
    h = struct.unpack('<8Q', head)
    header = {'magic': head[:8].decode('latin1'), 'version': h[1], 'slots': h[2],
              'words': h[3], 'writes': h[4], 'lost': h[5], 'conflicts': h[6]}
    version = h[1]
    words = 8 if version == 2 else 9
    if head[:8] not in (b'XKEPOL02', b'XKEPOL03') or version not in (2, 3) or h[2] != SLOTS or h[3] != words:
        raise RuntimeError('invalid epoll diagnostic header')
    entries = []
    counts = {}
    odd = 0
    invalid = 0
    stale = 0
    duplicates = 0
    seen = set()
    writes = h[4]
    low = max(1, writes - SLOTS + 1)
    entry = words * 8
    for i in range(SLOTS):
        v = struct.unpack_from(f'<{words}Q', raw, i * entry)
        if v[0] == 0:
            continue
        if v[0] & 1:
            odd += 1
            continue
        seq = v[0] // 2
        if seq < 1 or seq > writes or i != (seq - 1) % SLOTS:
            invalid += 1
            continue
        if seq < low:
            stale += 1
            continue
        if seq in seen:
            duplicates += 1
            continue
        seen.add(seq)
        kind = KINDS.get(v[1], str(v[1]))
        counts[kind] = counts.get(kind, 0) + 1
        tid = v[7] >> 32
        entries.append({'seq': seq, 'kind': kind, 'epoll_id': hex(v[2]),
                        'fd': struct.unpack('<i', struct.pack('<I', v[3] & 0xffffffff))[0],
                        'file_id': hex(v[4]), 'events': v[5] & 0xffffffff,
                        'flags': (v[5] >> 32) & 0xffffffff, 'ticks': v[6],
                        'tid': None if tid == 0xffffffff else tid,
                        'ctx': 'kernel' if (v[7] >> 16) & 0xff == 2 else 'user',
                        'cpu': v[7] & 0xffff, 'pid': v[8] if words > 8 else None})
    entries.sort(key=lambda e: e['seq'])
    expected = min(writes, SLOTS)
    return {'header': header, 'entry_count': len(entries), 'counts': counts, 'entries': entries,
            'odd_records': odd, 'invalid_seq': invalid,
            'stale_records': stale, 'duplicate_seq': duplicates,
            'retained_window_complete': len(entries) == expected and stale == 0,
            'whole_lifecycle_complete': writes <= SLOTS and h[6] == 0 and odd == 0,
            'incomplete': bool(h[6] or odd or invalid or stale or duplicates),
            'truncated': writes > SLOTS}


def decode_reg_table(head, raw):
    """Decode the schema4 registration snapshot (XKEPOL04, 12 words/slot).

    Unlike the event ring this is a current-state table: one row per live
    `(epoll instance, fd, file)` key, rewritten on every control commit.  A row
    proves the interest was installed with the recorded mask and that it owned
    `reg_count` poll-source registrations at commit time.
    """
    h = struct.unpack('<8Q', head)
    header = {'magic': head[:8].decode('latin1'), 'version': h[1], 'slots': h[2],
              'words': h[3], 'writes': h[4], 'probe_exhausted': h[5],
              'writer_conflicts': h[6], 'reserved': h[7]}
    if head[:8] != REG_MAGIC or h[1] != 4 or h[3] != REG_WORDS or h[2] == 0:
        raise RuntimeError('invalid epoll registration header')
    if len(raw) != h[2] * REG_WORDS * 8:
        raise RuntimeError(f'registration length mismatch: {len(raw)} != slots*words*8')
    rows, odd, invalid = [], [], []
    keys = {}
    for i in range(h[2]):
        v = struct.unpack_from(f'<{REG_WORDS}Q', raw, i * REG_WORDS * 8)
        if v[0] == 0:
            continue
        if v[0] & 1:
            odd.append(i)
            continue
        seq = v[0] // 2
        if seq < 1 or seq > h[4]:
            invalid.append(i)
            continue
        state = REG_STATES.get(v[1], str(v[1]))
        keys.setdefault((v[2], v[4], v[5]), []).append(i)
        tid = v[10] >> 32
        rows.append({
            'slot': i, 'seq': seq, 'state': state,
            'epoll_id': hex(v[2]), 'instance_serial': v[3],
            'fd': struct.unpack('<i', struct.pack('<I', v[4] & 0xffffffff))[0],
            'file_id': hex(v[5]),
            'events': v[6] & 0xffffffff, 'flags': (v[6] >> 32) & 0xffffffff,
            'reg_generation': v[7], 'reg_count': v[8],
            'in_queue': bool((v[9] >> 32) & 1),
            'ctx': 'kernel' if (v[9] >> 16) & 0xff == 2 else 'user',
            'cpu': v[9] & 0xffff,
            'tid': None if tid == 0xffffffff else tid,
            'pid': v[10] & 0xffffffff,
            'ticks': v[11],
        })
    rows.sort(key=lambda r: (r['ticks'], r['seq']))
    counts = {}
    for r in rows:
        counts[r['state']] = counts.get(r['state'], 0) + 1
    live = [r for r in rows if r['state'] in REG_LIVE_STATES]
    waiters = [r for r in live if r['reg_count'] > 0]
    duplicated = [{'epoll_id': hex(k[0]), 'fd': k[1], 'file_id': hex(k[2]), 'slots': v}
                  for k, v in keys.items() if len(v) > 1]
    return {
        'header': header, 'table': 'reg', 'row_count': len(rows), 'counts': counts,
        'live_rows': len(live), 'live_with_registration': len(waiters),
        'instances': len({r['instance_serial'] for r in rows}),
        'pids': sorted({r['pid'] for r in rows if r['pid']}),
        'duplicate_keys': duplicated, 'odd_records': len(odd), 'invalid_seq': len(invalid),
        'rows': rows,
        'incomplete': bool(h[5] or h[6] or odd or invalid or duplicated),
        'truncated': bool(h[5]),
    }



def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--session', required=True)
    ap.add_argument('--table', choices=('event', 'reg'), default='event')
    ap.add_argument('--symbol', default=None, help='absolute virtual address; overrides --elf')
    ap.add_argument('--elf', default=None, help='matching ELF used to resolve the table symbol')
    ap.add_argument('--phys-base', default='0x40200000')
    ap.add_argument('--out', required=True)
    ap.add_argument('--raw', required=True)
    ap.add_argument('--resume', action='store_true')
    ap.add_argument('--qmp-port', type=int, default=0,
                    help='use this QMP port instead of the first -qmp in qemu-cmd.txt')
    args = ap.parse_args()
    s = pathlib.Path(args.session)
    cmd = (s / 'qemu-cmd.txt').read_text(encoding='utf-8', errors='replace')
    port = args.qmp_port or int(re.search(r'-qmp\s+tcp:127\.0\.0\.1:(\d+)', cmd).group(1))
    if args.symbol:
        symbol = int(args.symbol, 0)
    elif args.elf:
        from host.elf_symbol import symbol_value
        name = 'XK_EPOLL_REG' if args.table == 'reg' else 'XK_EPOLL_DIAG'
        symbol = symbol_value(args.elf, name)
    elif args.table == 'event':
        symbol = 0xffff800000811040
    else:
        raise SystemExit('--table reg needs --elf or --symbol')
    base = int(args.phys_base, 0)
    phys = base + (symbol - 0xffff800000000000)
    q = Qmp(port)
    result = {'schema': 'xk-epoll-diag/1', 'session': str(s), 'table': args.table,
              'symbol': hex(symbol), 'physical': hex(phys)}
    try:
        q.cmd({'execute': 'stop'})
        status = q.cmd({'execute': 'query-status'})
        result['status'] = status
        if status.get('status') not in ('paused', 'shutdown'):
            raise RuntimeError('QMP is neither paused nor shutdown')
        head = read(q, phys, HEADER)
        h0 = struct.unpack('<8Q', head)
        version, slots, words = h0[1], h0[2], h0[3]
        total = slots * words * 8
        if total <= 0 or total > 1 << 20:
            raise RuntimeError(f'invalid table length {total}')
        raw = read(q, phys + HEADER, total)
        pathlib.Path(args.raw).write_bytes(head + raw)
        result['raw_bytes'] = len(head) + len(raw)
        result['sha256'] = hashlib.sha256(head + raw).hexdigest()
        result.update(decode_reg_table(head, raw) if args.table == 'reg'
                      else decode_table(head, raw))
    finally:
        if args.resume:
            try: q.cmd({'execute': 'cont'})
            except Exception: pass
        q.close()
    pathlib.Path(args.out).write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    keys = ('header', 'table', 'entry_count', 'row_count', 'counts', 'status',
            'live_rows', 'live_with_registration')
    print(json.dumps({k: result[k] for k in keys if k in result}, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

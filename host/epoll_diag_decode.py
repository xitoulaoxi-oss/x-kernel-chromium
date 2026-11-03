#!/usr/bin/env python3
"""Read XK_EPOLL_DIAG from a frozen guest via QMP."""
from __future__ import annotations
import argparse, json, pathlib, re, struct, sys, hashlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from host.qmp_memory_export import Qmp  # noqa: E402

MAGIC = b'XKEPOL01'
HEADER = 64
SLOTS = 2048
WORDS = 8
ENTRY = WORDS * 8
KINDS = {1: 'ADD', 2: 'MOD', 3: 'DEL', 4: 'QUEUE', 5: 'WAKE', 6: 'CONSUME'}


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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--session', required=True)
    ap.add_argument('--symbol', default='0xffff800000811040')
    ap.add_argument('--phys-base', default='0x40200000')
    ap.add_argument('--out', required=True)
    ap.add_argument('--raw', required=True)
    ap.add_argument('--resume', action='store_true')
    args = ap.parse_args()
    s = pathlib.Path(args.session)
    cmd = (s / 'qemu-cmd.txt').read_text(encoding='utf-8', errors='replace')
    port = int(re.search(r'-qmp\s+tcp:127\.0\.0\.1:(\d+)', cmd).group(1))
    symbol = int(args.symbol, 0); base = int(args.phys_base, 0)
    phys = base + (symbol - 0xffff800000000000)
    q = Qmp(port)
    result = {'schema': 'xk-epoll-diag/1', 'session': str(s), 'symbol': hex(symbol), 'physical': hex(phys)}
    try:
        q.cmd({'execute': 'stop'})
        status = q.cmd({'execute': 'query-status'})
        result['status'] = status
        if status.get('status') != 'paused':
            raise RuntimeError('QMP did not pause')
        head = read(q, phys, HEADER)
        h = struct.unpack('<8Q', head)
        result['header'] = {'magic': head[:8].decode('latin1'), 'version': h[1], 'slots': h[2],
                            'words': h[3], 'writes': h[4], 'lost': h[5]}
        if head[:8] != MAGIC or h[2] != SLOTS or h[3] != WORDS:
            raise RuntimeError('invalid epoll diagnostic header')
        raw = read(q, phys + HEADER, SLOTS * ENTRY)
        pathlib.Path(args.raw).write_bytes(head + raw)
        result['sha256'] = hashlib.sha256(head + raw).hexdigest()
        entries = []
        counts = {}
        for i in range(SLOTS):
            v = struct.unpack_from('<8Q', raw, i * ENTRY)
            if v[0] == 0 or v[0] & 1:
                continue
            kind = KINDS.get(v[1], str(v[1]))
            counts[kind] = counts.get(kind, 0) + 1
            entries.append({'seq': v[0] // 2, 'kind': kind, 'epoll_id': hex(v[2]),
                            'fd': struct.unpack('<i', struct.pack('<I', v[3] & 0xffffffff))[0],
                            'file_id': hex(v[4]), 'events': v[5] & 0xffffffff,
                            'flags': (v[5] >> 32) & 0xffffffff, 'ticks': v[6],
                            'tid': v[7] >> 32, 'cpu': v[7] & 0xffffffff})
        entries.sort(key=lambda e: e['seq'])
        result.update({'entry_count': len(entries), 'counts': counts, 'entries': entries,
                       'truncated': len(entries) >= SLOTS})
    finally:
        if args.resume:
            try: q.cmd({'execute': 'cont'})
            except Exception: pass
        q.close()
    pathlib.Path(args.out).write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({k: result[k] for k in ('header', 'entry_count', 'counts', 'status') if k in result}, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

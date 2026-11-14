#!/usr/bin/env python3
"""Collect the extra facts the task book's candidate list asks for.

Section 2.2 wants the candidate list to record the binaries *and* the pieces that
decide what actually ran: the guest helper scripts, the observation tool versions
and the ELF build-id.  This prints those rows so candidates.md can carry measured
values instead of "see file".
"""
from __future__ import annotations

import hashlib
import pathlib
import struct
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent

SCRIPTS = [
    'guest/06-fetch-pages.sh', 'guest/x1-input.sh', 'guest/x2-xorg.sh', 'guest/y3-jwm-stock.sh',
    'guest/x4-win1-ipgpu.sh', 'guest/x7-interaction-ipgpu.sh', 'guest/c2-perf-launch.sh',
    'guest/c2-perf-launch.angle.sh', 'guest/fb2-baseline.sh', 'guest/hb2.sh', 'guest/hb2-start.sh',
    'guest/fault-renderer.sh', 'guest/cont-test.sh', 'guest/serve-pages.txt',
    'host/xkwin.ps1', 'host/page_probe.py', 'host/browser_probe.py', 'host/process_identity_check.py',
    'host/perf_run.py', 'host/epoll_diag_decode.py', 'host/ring_capture.py', 'host/ring_decode.py',
    'tests/f2-chain.ps1', 'tests/f2-verdict.py', 'tests/coldstart20.py', 'tests/stability30b.ps1',
    'tests/hang_probe.py', 'tests/leak_probe.py', 'tests/f8-faults.ps1', 'tests/four_metrics.py',
    'tests/check_delivery_links.py', 'tests/make_delivery_manifest.py', 'tests/check_evidence_sessions.py', 'tests/final_acceptance.py',
]


def sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def elf_build_id(path: pathlib.Path) -> str | None:
    """Read the .note.gnu.build-id from a little-endian ELF64 file."""
    data = path.read_bytes()
    if data[:4] != b'\x7fELF' or data[4] != 2 or data[5] != 1:
        return None
    e_shoff, = struct.unpack_from('<Q', data, 0x28)
    e_shentsize, e_shnum, e_shstrndx = struct.unpack_from('<HHH', data, 0x3A)
    sections = []
    for i in range(e_shnum):
        off = e_shoff + i * e_shentsize
        name, typ, _flags, _addr, _off, _size, _link, _info, _align, entsize = \
            struct.unpack_from('<IIQQQQIIQQ', data, off)
        sections.append((name, typ, _off, _size))
    if e_shstrndx >= len(sections):
        return None
    str_off = sections[e_shstrndx][2]
    for name, typ, off, size in sections:
        if typ != 7:  # SHT_NOTE
            continue
        end = off + size
        p = off
        while p + 12 <= end:
            namesz, descsz, ntype = struct.unpack_from('<III', data, p)
            p += 12
            name = data[p:p + namesz].rstrip(b'\0')
            p += (namesz + 3) & ~3
            desc = data[p:p + descsz]
            p += (descsz + 3) & ~3
            if name == b'GNU' and ntype == 3:
                return desc.hex()
    return None


def main() -> int:
    print('## script hashes')
    for rel in SCRIPTS:
        p = ROOT / rel
        print(f'| `{rel}` | {"`" + sha256(p) + "`" if p.exists() else "MISSING"} |')
    print()
    print('## build id')
    for elf in ('artifacts/kernel-qual1.elf', 'artifacts/kernel-qual2.elf'):
        p = ROOT / elf
        print(f'| `{elf}` | {elf_build_id(p) if p.exists() else "MISSING"} |')
    return 0


if __name__ == '__main__':
    sys.exit(main())

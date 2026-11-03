#!/usr/bin/env python3
"""Minimal ELF64 symbol lookup for the kernel diagnostic runners."""
from __future__ import annotations
import struct


def symbol_value(path, name):
    data = open(path, 'rb').read()
    if data[:4] != b'\x7fELF' or data[4] != 2 or data[5] != 1:
        raise ValueError('not a little-endian ELF64 file')
    e_shoff, = struct.unpack_from('<Q', data, 0x28)
    e_shentsize, e_shnum, e_shstrndx = struct.unpack_from('<HHH', data, 0x3A)
    sections = []
    for i in range(e_shnum):
        off = e_shoff + i * e_shentsize
        sh_name, sh_type, sh_flags, sh_addr, sh_offset, sh_size, sh_link, sh_info, sh_addralign, sh_entsize = struct.unpack_from('<IIQQQQIIQQ', data, off)
        sections.append(dict(name=sh_name, type=sh_type, addr=sh_addr, offset=sh_offset, size=sh_size, link=sh_link, entsize=sh_entsize))
    symtab = next((s for s in sections if s['type'] == 2), None)
    if not symtab:
        raise ValueError('no .symtab')
    strtab = sections[symtab['link']]
    strings = data[strtab['offset']:strtab['offset'] + strtab['size']]
    count = symtab['size'] // symtab['entsize']
    for i in range(count):
        off = symtab['offset'] + i * symtab['entsize']
        st_name, st_info, st_other, st_shndx, st_value, st_size = struct.unpack_from('<IBBHQQ', data, off)
        end = strings.find(b'\0', st_name)
        if end < 0:
            continue
        if strings[st_name:end].decode('utf-8', 'replace') == name:
            return st_value
    raise KeyError(name)

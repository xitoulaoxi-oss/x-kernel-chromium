#!/usr/bin/env python3
"""Offline checks for the three-state QEMU process probe used by final acceptance."""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'host'))
sys.path.insert(0, str(ROOT / 'tests'))

from verify_t22 import qemu_probe  # noqa: E402
from final_acceptance import qemu_idle_check  # noqa: E402


def denied():
    raise PermissionError('Access is denied')


def missing():
    raise FileNotFoundError('tasklist')


cases = 0


def check(label: str, condition: bool, detail: str = '') -> None:
    global cases
    cases += 1
    print(f'{"PASS" if condition else "FAIL"}  {label}  {detail}')


report = qemu_probe([('tasklist', denied), ('powershell', lambda: False)])
check('denied tasklist falls back to a reliable zero', report['state'] == 'idle' and report['source'] == 'powershell', str(report))

report = qemu_probe([('tasklist', missing), ('powershell', denied)])
check('all Windows probes unavailable is its own state', report['state'] == 'unavailable' and 'no reliable' in report['detail'], str(report))

report = qemu_probe([('tasklist', denied), ('powershell', lambda: True)])
check('an active QEMU is still detected through the fallback', report['state'] == 'running' and report['source'] == 'powershell', str(report))

report = qemu_probe([('tasklist', lambda: False)])
check('a single reliable zero is idle', report['state'] == 'idle', str(report))

name, status, detail = qemu_idle_check(lambda: {'state': 'running', 'source': 'test'})
check('running becomes a package FAIL', status == 'FAIL', detail)

name, status, detail = qemu_idle_check(lambda: {'state': 'idle', 'source': 'test'})
check('idle becomes a package PASS', status == 'PASS', detail)

name, status, detail = qemu_idle_check(lambda: {'state': 'unavailable', 'detail': 'denied'})
check('unavailable is a separate ENV item', status == 'ENV', detail)

name, status, detail = qemu_idle_check(lambda: (_ for _ in ()).throw(PermissionError('denied')))
check('a raising probe is a separate ENV item', status == 'ENV', detail)

print(f'\n{qemu_probe.__name__}: {cases} checks')
raise SystemExit(0 if cases == 8 else 1)

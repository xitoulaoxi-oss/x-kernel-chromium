#!/usr/bin/env python3
"""Score one F2 chain session: same-session functional verdict from raw evidence.

Reads only files the harness and probes wrote into a single session directory.
Nothing is inferred from a file existing alone: every item names the JSON field
that made it pass, and a missing file is a failure, not "unknown = pass".

Usage: python tests/f2-verdict.py <session-dir> [--out f2-verdict.json]
Exit 0 only when every required item passes.
"""
from __future__ import annotations

import argparse
import glob
import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'host'))
from f2_window_identity import assess_session

INDEX = 'file:///usr/share/kiosk/official/index.html'
INTERACTION = 'file:///usr/share/kiosk/official/interaction.html'
LAYOUT = 'file:///usr/share/kiosk/official/layout.html'
ANSI = re.compile(r'\x1b\[[0-9;?]*[a-zA-Z]')


def load(path: pathlib.Path):
    try:
        return json.loads(path.read_text(encoding='utf-8-sig'))
    except (OSError, ValueError):
        return None


def step(session: pathlib.Path, mode: str):
    """Return (name, doc) for the last step-*-<mode>.json, or (None, None)."""
    hits = sorted(session.glob(f'step-*-{mode}.json'))
    if not hits:
        return None, None
    return hits[-1].name, load(hits[-1])


def rows_pass(doc, prefix: str) -> bool:
    rows = (doc or {}).get('rows') or {}
    vals = [rows.get(f'{prefix}{i}') for i in range(1, 7)]
    return all(isinstance(v, dict) and v.get('pass') is True for v in vals)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('session')
    ap.add_argument('--out', default=None)
    ap.add_argument('--expected-input', default='hello x-kernel')
    args = ap.parse_args()
    s = pathlib.Path(args.session)
    if not s.is_dir():
        raise SystemExit(f'no such session: {s}')
    items = []

    def add(item, ok, evidence, detail=''):
        items.append({'item': item, 'pass': bool(ok), 'evidence': evidence, 'detail': detail})

    # 1. static index page rendered with a real document
    js_name, js = step(s, 'js')
    page_name, page = step(s, 'page')
    add('index page complete (DOM/URL/title)', bool(page and page.get('ok') and page.get('url') == INDEX),
        page_name or 'step-*-page.json', (page or {}).get('error'))

    # 2. interaction self-test T1-T6 really ran and passed
    add('interaction T1-T6 (DOM/event/number/timer/JSON/Promise)',
        bool(js and js.get('ok') and rows_pass(js, 'T') and js.get('verdict_pass') is True),
        js_name or 'step-*-js.json',
        {k: (v or {}).get('pass') for k, v in ((js or {}).get('rows') or {}).items() if k.startswith('T')})

    # 3. keyboard echo from real QMP keys
    in_name, inp = step(s, 'input')
    add('keyboard echo (real key events -> form field)',
        bool(inp and inp.get('ok') and inp.get('keyboard_value') == args.expected_input),
        in_name or 'step-*-input.json', (inp or {}).get('keyboard_value'))

    # 4. mouse click caused a real navigation to layout.html
    css_name, css = step(s, 'css')
    add('mouse click -> navigation to layout page',
        bool(css and css.get('url') == LAYOUT and css.get('navigation_id')),
        css_name or 'step-*-css.json', (css or {}).get('url'))

    # 5. layout C1-C6 with geometry probe
    layout_probe = load(s / 'css-layout.json')
    add('layout C1-C6 (geometry/layout checks)', bool(css and css.get('ok') and rows_pass(css, 'C')),
        css_name or 'step-*-css.json',
        {k: (v or {}).get('pass') for k, v in ((css or {}).get('rows') or {}).items() if k.startswith('C')})
    add('layout geometry compared against Linux reference', bool(layout_probe and layout_probe.get('ok')),
        'css-layout.json', (layout_probe or {}).get('error'))

    # 6. browser + renderer roles, joined to same-session guest procfs
    roles = load(s / 'browser-processes.json')
    identity = load(s / 'process-identity.json')
    add('browser/renderer roles from Chromium SystemInfo', bool(roles and roles.get('ok')
        and roles.get('browser_pids') and roles.get('renderer_pids')), 'browser-processes.json',
        (roles or {}).get('error'))
    add('roles joined to guest procfs (ppid chain, live threads)', bool(identity and identity.get('ok')),
        'process-identity.json', (identity or {}).get('error'))

    # 7. two windows and a real A->B->A switch
    console = ''
    if (s / 'console.log').is_file():
        console = ANSI.sub('', (s / 'console.log').read_text(encoding='utf-8', errors='replace'))
    lists = re.findall(r'_NET_CLIENT_LIST\(WINDOW\): window id # ([0-9a-fx, ]+)', console)
    wid = re.findall(r'0x[0-9a-f]+', lists[-1]) if lists else []
    actives = re.findall(r'_NET_ACTIVE_WINDOW\(WINDOW\): window id # (0x[0-9a-f]+)', console)
    switch_ok = len(set(wid)) >= 2 and bool(actives) and actives[-1] in wid
    add('two windows present', len(set(wid)) >= 2, 'console.log _NET_CLIENT_LIST', wid)
    window_identity = assess_session(s)
    add('same live browser and active-window A -> B -> A', window_identity.get('ok') is True,
        'console.log, tx-trace.jsonl, browser-role-order.json, browser-processes.json', window_identity)
    add('active window is one of them after switching', switch_ok, 'console.log _NET_ACTIVE_WINDOW', actives[-3:])
    shots = sorted(p.name for p in s.glob('*-after-key-alttab*.png'))
    add('alt+tab screenshots captured', len(shots) >= 2, ','.join(shots), len(shots))

    # 8. session-level completeness
    final = load(s / 'zz-final.stats.json')
    add('final frame is not blank', bool(final and final.get('blank') is False),
        'zz-final.stats.json', (final or {}).get('colors'))
    add('no harness error', not (s / 'harness-error.txt').exists(), 'harness-error.txt',
        (s / 'harness-error.txt').read_text(encoding='utf-8', errors='replace').strip()
        if (s / 'harness-error.txt').exists() else '')

    passed = sum(1 for i in items if i['pass'])
    doc = {
        'schema': 'xk-f2-verdict/1',
        'session': str(s),
        'items': items,
        'passed': passed,
        'total': len(items),
        'ok': passed == len(items),
        'same_session': True,
        'note': 'Every item is read from this one session directory; no cross-session stitching.',
    }
    out = pathlib.Path(args.out) if args.out else (s / 'f2-verdict.json')
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    for i in items:
        print(('PASS ' if i['pass'] else 'FAIL ') + i['item'] + ('' if i['pass'] else f"  << {i['detail']}"))
    print(f"{passed}/{len(items)} items pass")
    return 0 if doc['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())

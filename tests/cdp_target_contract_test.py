import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'host'))
from page_probe import select_target, wait_for_target

U = 'file:///usr/share/kiosk/official/interaction.html'
T = {'id': 'A', 'type': 'page', 'url': U, 'title': 'i', 'webSocketDebuggerUrl': 'ws://x/a'}
T2 = {'id': 'B', 'type': 'page', 'url': U, 'title': 'i2', 'webSocketDebuggerUrl': 'ws://x/b'}

failures = []
def check(name, cond, detail=''):
    print(('PASS ' if cond else 'FAIL ') + name + ('' if cond else f' {detail}'))
    if not cond: failures.append(name)

r = select_target([], U)
check('0 targets -> TARGET_MISSING', r['status'] == 'TARGET_MISSING', r)
r = select_target([T2], U)
check('one target -> selected', r['status'] == 'TARGET_SELECTED' and r['target']['id'] == 'B', r)
r = select_target([T, T2], U)
check('two same URL -> TARGET_AMBIGUOUS, no first pick', r['status'] == 'TARGET_AMBIGUOUS', r)
r = select_target([T], U, target_id='B')
check('explicit missing id -> TARGET_MISSING', r['status'] == 'TARGET_MISSING', r)
r = select_target([T], 'file:///other.html', target_id='A')
check('explicit id URL mismatch -> TARGET_URL_MISMATCH', r['status'] == 'TARGET_URL_MISMATCH', r)
r = select_target([T], 'file:///other.html')
check('URL absent -> TARGET_MISSING', r['status'] == 'TARGET_MISSING', r)
r = select_target([{'id': 'W', 'type': 'worker', 'url': U}], U)
check('non-page target is not selectable', r['status'] == 'TARGET_MISSING', r)

# Bounded 0->1 registration: first fetch empty, second has the target.
seq = [[], [T]]
now = [0.0]
def fetch():
    return (seq.pop(0) if seq else [T]), 't'
r = wait_for_target(fetch, U, timeout_sec=5, interval_sec=1.0, sleep=lambda s: now.__setitem__(0, now[0] + s),
                    clock=lambda: now[0])
check('delayed 0->1 registers within bound', r['status'] == 'TARGET_SELECTED' and len(r['attempts']) == 2, r)

now = [0.0]
r = wait_for_target(lambda: ([], 't'), U, timeout_sec=3, interval_sec=1.0,                    sleep=lambda s: now.__setitem__(0, now[0] + s), clock=lambda: now[0])
check('always 0 -> TARGET_MISSING at bound', r['status'] == 'TARGET_MISSING' and r['elapsed_s'] >= 3, r)

# Ambiguity must not wait/pick.
calls = []
def two():
    calls.append(1); return [T, T2], 't'
r = wait_for_target(two, U, timeout_sec=5, interval_sec=1.0)
check('ambiguous returns immediately', r['status'] == 'TARGET_AMBIGUOUS' and len(calls) == 1, r)

print('CDP-TARGET-CONTRACT-TESTS-PASS' if not failures else f'{len(failures)} FAILURES')
raise SystemExit(1 if failures else 0)

import pathlib, struct, sys
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'host'))
from epoll_diag_decode import decode_table, decode_reg_table, MAGIC, REG_MAGIC, SLOTS
E = 64
REG_SLOTS = 512
REG_WORDS = 12

failures = []
def check(name, cond, detail=''):
    print(('PASS ' if cond else 'FAIL ') + name + ('' if cond else f' {detail}'))
    if not cond: failures.append(name)


def build(seqs, writes, conflicts=0):
    head = bytearray(64)
    head[:8] = MAGIC
    struct.pack_into('<8Q', head, 0, int.from_bytes(MAGIC, 'little'), 2, SLOTS, 8, writes, 0, conflicts, 0)
    raw = bytearray(SLOTS * E)
    for seq in seqs:
        slot = (seq - 1) % SLOTS
        struct.pack_into('<8Q', raw, slot * E, seq * 2, 1, 0x1000, 7, 0x2000, 1, 123, 1)
    return bytes(head), bytes(raw)


h, r = build([1, 2, 3], 3)
d = decode_table(h, r)
check('latest committed seq == writes is valid', d['entry_count'] == 3 and d['invalid_seq'] == 0, d)
check('finite window starts at 1', d['entries'][0]['seq'] == 1 and d['entries'][-1]['seq'] == 3, d)

h, r = build(range(1, 2049), 2048)
d = decode_table(h, r)
check('full ring 2048 records', d['entry_count'] == 2048 and d['retained_window_complete'], d)

h, r = build(range(2, 2050), 2049)
d = decode_table(h, r)
check('post-wrap window is 2..2049', d['entry_count'] == 2048 and d['entries'][0]['seq'] == 2 and d['entries'][-1]['seq'] == 2049, d['entries'][:1] + d['entries'][-1:])

h, r = build([2], 2050)
d = decode_table(h, r)
check('below window is stale', d['stale_records'] == 1 and d['entry_count'] == 0, d)

h, r = build([4], 3)
d = decode_table(h, r)
check('future seq invalid', d['invalid_seq'] == 1, d)

h, r = build([3], 3)
r = bytearray(r)
struct.pack_into('<Q', r, 0, 3 * 2)  # seq 3 belongs to slot 2, not 0
d = decode_table(h, r)
check('wrong physical slot invalid', d['invalid_seq'] == 1, d)

h, r = build([1], 3)
r = bytearray(r); struct.pack_into('<Q', r, 0, 1 * 2 + 1)
d = decode_table(h, r)
check('odd in-progress slot is not decoded', d['entry_count'] == 0 and d['odd_records'] == 1, d)

for name, expected_low, expected_high in [('control', 1820, 3867), ('worker2', 13302, 15349)]:
    p = ROOT / f'experiments/FINALS-RUNS/20261103T190000Z/stall-recovery/R01/{name}/epoll.bin'
    data = p.read_bytes()
    d = decode_table(data[:64], data[64:])
    check(f'{name}: 2048 retained, no invalid', d['entry_count'] == 2048 and d['invalid_seq'] == 0 and d['stale_records'] == 0, d['header'])
    check(f'{name}: window {expected_low}..{expected_high}', d['entries'][0]['seq'] == expected_low and d['entries'][-1]['seq'] == expected_high, (d['entries'][0]['seq'], d['entries'][-1]['seq']))
    check(f'{name}: conflicts preserved', d['header']['conflicts'] in (4, 166) and d['incomplete'], d['header'])

def build_reg(rows, writes, probe=0, conflicts=0):
    head = bytearray(64)
    head[:8] = REG_MAGIC
    struct.pack_into('<8Q', head, 0, int.from_bytes(REG_MAGIC, 'little'), 4, REG_SLOTS, REG_WORDS,
                     writes, probe, conflicts, 0)
    raw = bytearray(REG_SLOTS * REG_WORDS * 8)
    for slot, seq, state, fd, reg_count in rows:
        struct.pack_into('<12Q', raw, slot * REG_WORDS * 8,
                         seq * 2, state, 0xffff000073698810, 7, fd, 0x2000, 1, 3, reg_count,
                         0, (265 << 32) | 244, 123)
    return bytes(head), bytes(raw)


h, r = build_reg([(0, 1, 1, 28, 2)], 1)
d = decode_reg_table(h, r)
check('reg: registered row with live waiter', d['live_rows'] == 1 and d['live_with_registration'] == 1
      and d['rows'][0]['state'] == 'REGISTERED' and d['rows'][0]['pid'] == 244, d)
check('reg: instance serial and fd decoded', d['instances'] == 1 and d['rows'][0]['fd'] == 28
      and d['rows'][0]['reg_count'] == 2, d['rows'][:1])

h, r = build_reg([(0, 1, 3, 28, 0)], 1)
d = decode_reg_table(h, r)
check('reg: deleted row is not live', d['live_rows'] == 0 and d['counts'] == {'DELETED': 1}, d['counts'])

h, r = build_reg([(0, 1, 1, 28, 1), (1, 2, 2, 28, 1)], 2)
d = decode_reg_table(h, r)
check('reg: duplicate key flagged', len(d['duplicate_keys']) == 1 and d['incomplete'], d['duplicate_keys'])

h, r = build_reg([(0, 1, 1, 28, 1)], 1, probe=2)
d = decode_reg_table(h, r)
check('reg: probe exhaustion marked truncated', d['truncated'] and d['incomplete'], d['header'])

try:
    decode_reg_table(b'XKEPOL04' + bytes(56), bytes(REG_SLOTS * REG_WORDS * 8))
    check('reg: bad version rejected', False)
except RuntimeError:
    check('reg: bad version rejected', True)

print('EPOLL-DECODE-TESTS-PASS' if not failures else f'{len(failures)} FAILURES')
raise SystemExit(1 if failures else 0)

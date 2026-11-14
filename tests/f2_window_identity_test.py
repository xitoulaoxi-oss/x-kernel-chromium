import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'host'))
from f2_window_identity import assess, snapshots

def window(active):
    return ('F2_WINDOW_ID_BEGIN\nF2_ACTIVE id=' + active + '\nF2_WINDOW id=0x10 pid=101 start=23\n'
            'F2_WINDOW id=0x11 pid=101 start=23\nF2_WINDOW_ID_END\n')

WINDOWS = window('0x10') + window('0x11') + window('0x10') + window('0x10')
TRACE = [
    {'direction': 'tx', 'text': 'sh /tmp/xk-f2-windows-identity.sh', 'seq': 1, 'at_utc': '2026-01-01T00:00:00Z'},
    {'direction': 'rx', 'status': 'ok', 'rc': 0, 'seq': 1, 'elapsed_ms': 100},
    {'direction': 'tx', 'text': 'sh /tmp/xk-f2-windows-identity.sh', 'seq': 2, 'at_utc': '2026-01-01T00:00:01Z'},
    {'direction': 'rx', 'status': 'ok', 'rc': 0, 'seq': 2, 'elapsed_ms': 100},
    {'direction': 'tx', 'text': 'sh /tmp/xk-f2-windows-identity.sh', 'seq': 3, 'at_utc': '2026-01-01T00:00:02Z'},
    {'direction': 'rx', 'status': 'ok', 'rc': 0, 'seq': 3, 'elapsed_ms': 100},
    {'direction': 'tx', 'text': 'sh /tmp/xk-f2-windows-identity.sh', 'seq': 4, 'at_utc': '2026-01-01T00:00:05Z'},
    {'direction': 'rx', 'status': 'ok', 'rc': 0, 'seq': 4, 'elapsed_ms': 100},
]
ORDER = {'role_started_utc': '2026-01-01T00:00:03Z', 'role_completed_utc': '2026-01-01T00:00:04Z',
         'snapshot_completed_utc': '2026-01-01T00:00:06Z', 'snapshot_script': '/tmp/xk-f2-windows-identity.sh'}
ROLES = {'ok': True, 'browser_pids': [101]}


class WindowIdentityTests(unittest.TestCase):
    def test_bracketed_same_browser(self):
        self.assertTrue(assess(WINDOWS, TRACE, ORDER, ROLES)['ok'])

    def test_separate_browser_and_reused_pid_rejected(self):
        self.assertFalse(assess(WINDOWS.replace('pid=101 start=23', 'pid=102 start=23', 1), TRACE, ORDER, ROLES)['ok'])
        self.assertFalse(assess(WINDOWS[:len(WINDOWS)//2] + WINDOWS[len(WINDOWS)//2:].replace('start=23', 'start=24'), TRACE, ORDER, ROLES)['ok'])

    def test_missing_and_incomplete_evidence_rejected(self):
        self.assertFalse(assess(window('0x10'), TRACE, ORDER, ROLES)['ok'])
        self.assertEqual(snapshots(WINDOWS + 'F2_WINDOW_ID_BEGIN\n'), [])
        self.assertFalse(assess(WINDOWS, TRACE[:-1], ORDER, ROLES)['ok'])

    def test_role_must_be_between_and_from_browser(self):
        self.assertFalse(assess(WINDOWS, TRACE, {**ORDER, 'role_started_utc': '2025-01-01T00:00:00Z'}, ROLES)['ok'])
        self.assertFalse(assess(WINDOWS, TRACE, ORDER, {'ok': True, 'browser_pids': [102]})['ok'])

    def test_active_window_sequence_required(self):
        self.assertFalse(assess(window('0x10') * 4, TRACE, ORDER, ROLES)['ok'])

    def test_receive_timestamp_is_used_for_order(self):
        trace = [dict(item) for item in TRACE]
        trace[5]['elapsed_ms'] = 5000
        trace[5]['at_utc'] = '2026-01-01T00:00:02.100000Z'
        self.assertTrue(assess(WINDOWS, trace, ORDER, ROLES)['ok'])

    def test_previous_fallback_rejected(self):
        self.assertFalse(assess('N4 fallback: second instance, own profile\n' + WINDOWS, TRACE, ORDER, ROLES)['ok'])


if __name__ == '__main__':
    unittest.main()

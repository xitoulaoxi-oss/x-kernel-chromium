import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'host'))
from renderer_role_join import candidates, join, ordered


def proc(pid, start, parent):
    return {'pid': pid, 'start_ticks': start, 'ppid': parent}


class RoleJoinTest(unittest.TestCase):
    def setUp(self):
        processes = {10: proc(10, 100, 1), 20: proc(20, 150, 10), 30: proc(30, 250, 20)}
        self.snapshots = [{'complete': True, 'truncated': False, 'processes': processes},
                          {'complete': True, 'truncated': False,
                           'processes': {k: dict(v) for k, v in processes.items()}}]
        self.rows = candidates('candidate_pid=30 start=250 parent=20 browser_candidate=10 browser_start=100 role=unknown')
        self.roles = {'ok': True, 'browser_pids': [10], 'renderer_pids': [30]}

    def test_same_boot_role_and_identity(self):
        result = join(self.snapshots, self.rows, self.roles, True)
        self.assertTrue(result['identity_valid'])
        self.assertEqual(result['matches'][0]['creation_seconds'], 1.5)

    def test_reused_pid_is_rejected(self):
        self.snapshots[1]['processes'][30]['start_ticks'] = 400
        self.assertFalse(join(self.snapshots, self.rows, self.roles, True)['identity_valid'])

    def test_zygote_child_without_role_is_rejected(self):
        self.roles['renderer_pids'] = []
        self.assertFalse(join(self.snapshots, self.rows, self.roles, True)['identity_valid'])

    def test_missing_bracketing_is_rejected(self):
        self.assertFalse(join(self.snapshots, self.rows, self.roles, False)['identity_valid'])

    def test_host_order_checks_completion(self):
        trace = [{'direction': 'tx', 'text': 'sh /tmp/xk-startup-process-snapshot.sh',
                  'seq': 1, 'at_utc': '2026-11-04T16:00:00Z'},
                 {'direction': 'rx', 'seq': 1, 'status': 'ok', 'rc': 0, 'elapsed_ms': 1000},
                 {'direction': 'tx', 'text': 'sh /tmp/xk-startup-process-snapshot.sh',
                  'seq': 2, 'at_utc': '2026-11-04T16:00:04Z'},
                 {'direction': 'rx', 'seq': 2, 'status': 'ok', 'rc': 0, 'elapsed_ms': 1000}]
        timing = {'role_started_utc': '2026-11-04T16:00:02Z',
                  'role_completed_utc': '2026-11-04T16:00:03Z',
                  'snapshot_completed_utc': '2026-11-04T16:00:06Z'}
        self.assertTrue(ordered(trace, timing))
        trace[-1]['rc'] = 1
        self.assertFalse(ordered(trace, timing))

    def test_explicit_receive_time_precedes_role(self):
        trace = [{'direction': 'tx', 'text': 'sh /tmp/xk-startup-process-snapshot.sh', 'seq': 1,
                  'at_utc': '2026-11-04T16:00:00Z'},
                 {'direction': 'rx', 'seq': 1, 'status': 'ok', 'rc': 0, 'elapsed_ms': 5000,
                  'at_utc': '2026-11-04T16:00:01Z'},
                 {'direction': 'tx', 'text': 'sh /tmp/xk-startup-process-snapshot.sh', 'seq': 2,
                  'at_utc': '2026-11-04T16:00:04Z'},
                 {'direction': 'rx', 'seq': 2, 'status': 'ok', 'rc': 0, 'elapsed_ms': 1000}]
        timing = {'role_started_utc': '2026-11-04T16:00:02Z', 'role_completed_utc': '2026-11-04T16:00:03Z',
                  'snapshot_completed_utc': '2026-11-04T16:00:06Z'}
        self.assertTrue(ordered(trace, timing))


if __name__ == '__main__':
    unittest.main()

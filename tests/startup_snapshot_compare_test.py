import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'host'))
from startup_snapshot_compare import compare, parse_snapshots


def sample(epoch, start=100, cpu=5, complete=True):
    return (f'STARTUP_SNAPSHOT_BEGIN epoch={epoch}\nSTARTUP_PID=10\n'
            f'CMD=chromium --type=renderer\nSTAT state=S ppid=5 utime={cpu} stime=2 start={start}\n'
            + ('STARTUP_SNAPSHOT_END\n' if complete else ''))


class SnapshotTest(unittest.TestCase):
    def test_matching_process_has_delta(self):
        result = compare(parse_snapshots(sample(100) + sample(140, cpu=8)))
        self.assertTrue(result['ok'])
        self.assertEqual(result['matched'][0]['cpu_ticks_delta'], 3)

    def test_reused_pid_not_joined(self):
        result = compare(parse_snapshots(sample(100) + sample(140, start=101)))
        self.assertTrue(result['ok'])
        self.assertEqual(result['matched'], [])

    def test_missing_starttime_is_not_identity(self):
        result = compare(parse_snapshots(sample(100, start=0) + sample(140, start=0)))
        self.assertEqual(result['matched'], [])
        self.assertIn('PID 10 has no reliable creation time', result['warnings'])

    def test_incomplete_snapshot_rejected(self):
        self.assertFalse(compare(parse_snapshots(sample(100) + sample(140, complete=False)))['ok'])

    def test_non_monotonic_wall_time_rejected(self):
        self.assertFalse(compare(parse_snapshots(sample(100) + sample(99)))['ok'])


if __name__ == '__main__':
    unittest.main()

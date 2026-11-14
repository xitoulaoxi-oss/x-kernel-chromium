import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'host'))
from failure_role_analysis import correlate


def snapshot(browser_start=5, network_start=12, truncated=False):
    return {'complete': True, 'truncated': truncated, 'processes': {
        10: {'start_ticks': browser_start, 'ppid': 1, 'state': 'S'},
        20: {'start_ticks': network_start, 'ppid': 10, 'state': 'S'}}}


ROLES = {'ok': True, 'processes': [{'id': 10, 'type': 'browser'}, {'id': 20, 'type': 'network.mojom.NetworkService'}]}


class FailureRoleTests(unittest.TestCase):
    def test_stable_roles(self):
        result = correlate([snapshot(), snapshot()], ROLES, True)
        self.assertTrue(result['ok'])
        self.assertEqual(len(result['matches']), 2)

    def test_reused_or_missing_process_is_unmatched(self):
        result = correlate([snapshot(), snapshot(network_start=13)], ROLES, True)
        self.assertEqual(result['unmatched'], [{'pid': 20, 'role': 'network.mojom.NetworkService'}])
        result = correlate([snapshot(), snapshot(browser_start=0)], ROLES, True)
        self.assertFalse(result['ok'])

    def test_incomplete_and_unordered_rejected(self):
        self.assertFalse(correlate([snapshot(), snapshot(truncated=True)], ROLES, True)['ok'])
        self.assertFalse(correlate([snapshot(), snapshot()], ROLES, False)['ok'])


if __name__ == '__main__':
    unittest.main()

import copy
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'host'))
from process_memory_aggregate import aggregate


def sample(t, first, second):
    return {'monotonic_ns': t, 'boot_id': 'boot', 'candidate_id': 'kernel',
            'kernel_sha256': 'a' * 64,
            'tree_complete': True, 'identity_valid': True,
            'processes': [{'pid': 1, 'start_ticks': 10, 'mm_id': 'a', 'rss_bytes': first},
                          {'pid': 2, 'start_ticks': 20, 'mm_id': 'b', 'rss_bytes': second}]}


class MemoryAggregationTest(unittest.TestCase):
    def setUp(self):
        self.doc = {'boot_id': 'boot', 'candidate_id': 'kernel',
                    'kernel_sha256': 'a' * 64, 'browser_pid': 1, 'browser_start_ticks': 10,
                    'window': {'start_ns': 0, 'end_ns': 20, 'max_gap_ns': 10},
                    'samples': [sample(0, 100, 10), sample(10, 10, 100), sample(20, 20, 20)]}

    def test_peak_is_maximum_simultaneous_sum(self):
        self.assertEqual(aggregate(self.doc)['peak_bytes'], 110)

    def test_missing_rss_is_not_zero(self):
        self.doc['samples'][0]['processes'][0]['rss_bytes'] = None
        self.assertFalse(aggregate(self.doc)['valid'])
        self.assertIsNone(aggregate(self.doc)['peak_bytes'])

    def test_shared_address_space_deduplicated(self):
        for row in self.doc['samples']:
            row['processes'][1]['mm_id'] = 'a'
            row['processes'][1]['rss_bytes'] = row['processes'][0]['rss_bytes']
        self.assertEqual(aggregate(self.doc)['peak_bytes'], 100)

    def test_incomplete_tree_and_bad_identity_rejected(self):
        self.doc['samples'][0]['tree_complete'] = False
        self.assertFalse(aggregate(self.doc)['valid'])
        self.doc['samples'][0]['tree_complete'] = True
        self.doc['samples'][0]['processes'][0]['start_ticks'] = 0
        self.assertFalse(aggregate(self.doc)['valid'])

    def test_sampling_gap_and_other_candidate_rejected(self):
        self.doc['samples'].pop(1)
        self.assertFalse(aggregate(self.doc)['valid'])
        other = copy.deepcopy(self.doc)
        other['samples'][0]['candidate_id'] = 'other'
        self.assertFalse(aggregate(other)['valid'])

    def test_browser_missing_or_pid_reused_rejected(self):
        self.doc['samples'][0]['processes'][0]['pid'] = 3
        self.assertFalse(aggregate(self.doc)['valid'])
        self.doc['samples'][0]['processes'][0]['pid'] = 1
        self.doc['samples'][0]['processes'][1]['pid'] = 1
        self.assertFalse(aggregate(self.doc)['valid'])


if __name__ == '__main__':
    unittest.main()

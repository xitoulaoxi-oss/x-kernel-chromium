import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SUMMARIZER = ROOT / 'host' / 'acceptance' / 'summarize_stability.py'


def schedule_rows(n=10, duplicate=False):
    rows = []
    for i in range(n):
        nav = 'nav-1' if duplicate and i == n - 1 else f'nav-{i + 1}'
        rows.append({
            'round': i + 1, 'planned_s': 60 + i * 120, 'sent_s': 60 + i * 120,
            'drift_s': 0.0, 'completed_s': 60 + i * 120 + 4.0,
            'navigation_id': nav, 'before_navigation_id': f'before-{i + 1}',
            'semantic_ok': True, 'colors': 835, 'ok': True,
        })
    return {'schedule': '10x120@60', 'count': n, 'interval_s': 120, 'start_s': 60,
            'hold_s': 1860, 'completed': n, 'total_s': 1860.0, 'rows': rows}


def write_session(root, schedule=True, duplicate=False, hb=40, final=True, crash=False):
    s = root / 'session'
    s.mkdir()
    if schedule:
        (s / 'load-schedule.json').write_text(json.dumps(schedule_rows(duplicate=duplicate)), encoding='utf-8')
    lines = [f'HB2 t={1700000000 + 30 * i} chrome=10 mem_mb=500' for i in range(hb)]
    if crash:
        lines.append('kernel panic - not syncing')
    (s / 'console.log').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    if final:
        (s / 'zz-final.stats.json').write_text(json.dumps({'colors': 835, 'blank': False}), encoding='utf-8')
    return s


def run(session):
    p = subprocess.run([sys.executable, str(SUMMARIZER), str(session), '--expect-minutes', '30'],
                       capture_output=True, text=True)
    doc = json.loads((session / 'stability-load.json').read_text(encoding='utf-8'))
    return p.returncode, doc


class StabilityContractTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_complete_session_passes_with_hb2_lines(self):
        rc, doc = run(write_session(self.root))
        self.assertEqual(rc, 0, doc.get('reasons'))
        self.assertEqual(doc['heartbeats']['count'], 40)
        self.assertEqual(doc['loads']['completed'], 10)

    def test_missing_schedule_fails(self):
        rc, doc = run(write_session(self.root, schedule=False))
        self.assertNotEqual(rc, 0)
        self.assertIn('no load-schedule.json', doc['reasons'])

    def test_duplicate_navigation_fails(self):
        rc, doc = run(write_session(self.root, duplicate=True))
        self.assertNotEqual(rc, 0)
        self.assertTrue(any('navigation' in r for r in doc['reasons']))

    def test_too_few_heartbeats_fails(self):
        rc, doc = run(write_session(self.root, hb=5))
        self.assertNotEqual(rc, 0)
        self.assertTrue(any('heartbeats' in r for r in doc['reasons']))

    def test_crash_marker_fails(self):
        rc, doc = run(write_session(self.root, crash=True))
        self.assertNotEqual(rc, 0)
        self.assertTrue(any('crash markers' in r for r in doc['reasons']))

    def test_missing_final_frame_fails(self):
        rc, doc = run(write_session(self.root, final=False))
        self.assertNotEqual(rc, 0)
        self.assertTrue(any('final frame' in r for r in doc['reasons']))


if __name__ == '__main__':
    unittest.main(verbosity=2)

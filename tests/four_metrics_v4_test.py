import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
PARSER = ROOT / 'host' / 'acceptance' / 'four_metrics_v4.py'
INDEX = 'file:///usr/share/kiosk/official/index.html'


def make_session(root, name, found=True):
    s = root / name
    s.mkdir()
    (s / 'frame-watch.json').write_text(json.dumps({'analysis': {
        'found': found, 'first_frame_s': 50.0, 'first_frame_bracket_s': 10.0}}), encoding='utf-8')
    (s / 'page-check.json').write_text(json.dumps({
        'ok': True, 'url': INDEX, 'ready_state': 'complete',
        'time_origin': 1000.0, 'page_load_end_ms': 14500.0}), encoding='utf-8')
    (s / 'console.log').write_text(
        'launch_marker_pid=80 marker22=3500\nrenderer_pid=266\n'
        'renderer_start22=5900\nRSDUMP n=150 max_kb=600000\n', encoding='utf-8')
    return s


def run(sessions, out):
    argv = [sys.executable, str(PARSER), '--out', str(out)]
    for s in sessions:
        argv += ['--session', str(s)]
    p = subprocess.run(argv, capture_output=True, text=True)
    return p.returncode, json.loads(out.read_text(encoding='utf-8'))


class FourMetricsV4Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_five_complete_sessions_pass(self):
        sessions = [make_session(self.root, f's{i}') for i in range(5)]
        rc, doc = run(sessions, self.root / 'out.json')
        self.assertEqual(rc, 0, doc['metrics'])
        self.assertEqual(doc['metrics']['first_frame']['summary']['median'], 50.0)
        self.assertEqual(doc['metrics']['page_load']['summary']['median'], 13500.0)
        self.assertEqual(doc['metrics']['creation']['summary']['median'], 24.0)
        self.assertEqual(doc['metrics']['memory']['summary']['median'], 600000 * 1024)
        self.assertEqual(doc['resource_budget']['verdict'], 'PASS')

    def test_four_sessions_are_not_enough(self):
        sessions = [make_session(self.root, f's{i}') for i in range(4)]
        rc, doc = run(sessions, self.root / 'out.json')
        self.assertNotEqual(rc, 0)
        self.assertFalse(doc['metrics']['first_frame']['valid'])
        self.assertEqual(doc['metrics']['first_frame']['n_valid'], 4)

    def test_failed_paint_is_kept_in_the_denominator(self):
        sessions = [make_session(self.root, f's{i}') for i in range(4)]
        sessions.append(make_session(self.root, 'fail', found=False))
        rc, doc = run(sessions, self.root / 'out.json')
        self.assertNotEqual(rc, 0)
        self.assertEqual(doc['metrics']['first_frame']['n_valid'], 4)
        self.assertEqual(doc['metrics']['first_frame']['n_total'], 5)

    def test_oversized_memory_fails_the_budget(self):
        sessions = []
        for i in range(5):
            s = make_session(self.root, f'm{i}')
            s.joinpath('console.log').write_text(
                'launch_marker_pid=80 marker22=3500\nrenderer_pid=266\n'
                'renderer_start22=5900\nRSDUMP n=150 max_kb=1600000\n', encoding='utf-8')
            sessions.append(s)
        rc, doc = run(sessions, self.root / 'out.json')
        self.assertEqual(doc['resource_budget']['verdict'], 'FAIL')
        self.assertGreater(doc['resource_budget']['peak_bytes'], 1_500_000_000)


if __name__ == '__main__':
    unittest.main(verbosity=2)

import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'host'))
from renderer_creation_analysis import analyze


class CreationAnalysisTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = pathlib.Path(self.tmp.name)
        self.console = ('launch_marker_pid=80 marker22=3503\nmarker_pid=80 marker22=3503\n'
                        'renderer_pid=266\nrenderer_pid_dump=266 renderer22=5923\n')
        (self.path / 'console.log').write_text(self.console, encoding='utf-8')
        for name, data in {
            'frame-watch.json': {'analysis': {'found': True}},
            'browser-processes.json': {'ok': True, 'browser_pids': [81], 'renderer_pids': [266]},
            'browser-identity.json': {'pid': 81, 'start_ticks': 3560, 'boot_id': 'boot'},
            'renderer-identity.json': {'pid': 266, 'start_ticks': 5923,
                                       'boot_id': 'boot', 'ancestry_verified': True},
            'measurement.json': {'boot_id': 'boot', 'candidate_id': 'kernel',
                                 'kernel_sha256': 'a' * 64, 'launcher_sha256': 'b' * 64,
                                 'protocol_id': 'v1', 'harness_exit_code': 0},
            'page-check.json': {'ok': True, 'navigation_id': 'navigation'},
            'qemu-metrics.json': {}, 'zz-final.stats.json': {'blank': False},
        }.items():
            (self.path / name).write_text(json.dumps(data), encoding='utf-8')

    def tearDown(self):
        self.tmp.cleanup()

    def test_consistent_identity(self):
        self.assertTrue(analyze(self.path)['valid'])
        self.assertEqual(analyze(self.path)['creation_seconds'], 23.63)

    def test_renderer_mismatch_is_rejected(self):
        (self.path / 'console.log').write_text(self.console.replace('renderer_pid_dump=266',
                                                                   'renderer_pid_dump=267'))
        self.assertFalse(analyze(self.path)['valid'])

    def test_missing_role_or_completion_is_rejected(self):
        (self.path / 'browser-processes.json').unlink()
        (self.path / 'qemu-metrics.json').unlink()
        result = analyze(self.path)
        self.assertFalse(result['valid'])
        self.assertIn('renderer role not independently verified in this session', result['reasons'])
        self.assertIn('session did not complete evidence collection', result['reasons'])

    def test_blank_frame_is_rejected(self):
        (self.path / 'frame-watch.json').write_text('{"analysis":{"found":false}}')
        self.assertFalse(analyze(self.path)['valid'])

    def test_marker_is_not_a_browser_creation_event(self):
        (self.path / 'browser-identity.json').unlink()
        self.assertIn('browser creation event or identity unavailable', analyze(self.path)['reasons'])


if __name__ == '__main__':
    unittest.main()

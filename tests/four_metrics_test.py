import contextlib
import io
import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import four_metrics


def write_load_session(session, rows):
    session.mkdir(parents=True, exist_ok=True)
    for i, row in enumerate(rows, start=1):
        (session / f'step-{i:02d}-page.json').write_text(json.dumps(row), encoding='utf-8')


def page(nav, url='file:///u/index.html'):
    return {'ok': True, 'navigation_id': nav, 'url': url,
            'time_origin': 1000 + len(nav), 'page_load_end_ms': 11000 + len(nav),
            'dom_content_loaded_ms': 10500, 'ready_state': 'complete'}


def hb(session, count=5):
    lines = [f'HB t={1700000000 + 60 * i} chrome=3 mem_mb={500 + i}' for i in range(count)]
    (session / 'console.log').write_text('\n'.join(lines) + '\n', encoding='utf-8')


class FourMetricsValidityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        self.out = self.root / 'four-metrics.json'

    def tearDown(self):
        self.tmp.cleanup()

    def run_tool(self, loads=(), perfs=()):
        argv = ['four_metrics.py', '--out', str(self.out)]
        for load in loads:
            argv += ['--load', str(load)]
        for perf in perfs:
            argv += ['--perf', str(perf)]
        old = sys.argv
        sys.argv = argv
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(four_metrics.main(), 0)
        finally:
            sys.argv = old
        return json.loads(self.out.read_text(encoding='utf-8'))

    def test_duplicate_navigation_is_one_sample(self):
        session = self.root / 'load1'
        write_load_session(session, [page('nav-1'), page('nav-1'), page('nav-2')])
        doc = self.run_tool(loads=[session])
        metric = doc['metrics']['page_load']
        self.assertEqual(len(metric['samples']), 2)

    def test_single_url_five_loads_is_valid(self):
        sessions = []
        for i in range(5):
            session = self.root / f'load{i}'
            write_load_session(session, [page(f'nav-{i}')])
            (session / 'measurement.json').write_text(json.dumps({
                'boot_id': f'boot-{i}', 'candidate_id': 'candidate-a',
                'launcher_sha256': 'a' * 64, 'protocol_id': 'cold-v1',
                'kernel_sha256': 'b' * 64, 'config_sha256': 'c' * 64,
                'rootfs_sha256': 'd' * 64, 'page_sha256': 'e' * 64,
                'cache_mode': 'cold'}), encoding='utf-8')
            sessions.append(session)
        metric = self.run_tool(loads=sessions)['metrics']['page_load']
        self.assertTrue(metric['valid'], metric.get('reason'))
        self.assertEqual(metric['summary']['n'], 5)

    def test_repeated_navigations_in_one_session_are_not_cold_boots(self):
        session = self.root / 'load1'
        write_load_session(session, [page(f'nav-{i}') for i in range(5)])
        metric = self.run_tool(loads=[session])['metrics']['page_load']
        self.assertFalse(metric['valid'])

    def test_different_candidates_are_not_pooled(self):
        sessions = []
        for i in range(5):
            session = self.root / f'load{i}'
            write_load_session(session, [page(f'nav-{i}')])
            (session / 'measurement.json').write_text(json.dumps({
                'boot_id': f'boot-{i}', 'candidate_id': 'b' if i == 4 else 'a',
                'launcher_sha256': 'a' * 64, 'protocol_id': 'cold-v1',
                'kernel_sha256': 'b' * 64, 'config_sha256': 'c' * 64,
                'rootfs_sha256': 'd' * 64, 'page_sha256': 'e' * 64,
                'cache_mode': 'cold'}), encoding='utf-8')
            sessions.append(session)
        self.assertFalse(self.run_tool(loads=sessions)['metrics']['page_load']['valid'])

    def test_unknown_navigation_or_invalid_time_is_not_a_sample(self):
        session = self.root / 'load1'
        missing = page('nav-1')
        missing.pop('navigation_id')
        backwards = page('nav-2')
        backwards['page_load_end_ms'] = backwards['time_origin'] - 1
        write_load_session(session, [missing, backwards])
        self.assertEqual(self.run_tool(loads=[session])['metrics']['page_load']['samples'], [])

    def test_mixed_urls_are_not_a_page_load_metric(self):
        session = self.root / 'load1'
        rows = [page(f'nav-{i}') for i in range(5)]
        rows.append(page('nav-x', 'file:///u/interaction.html'))
        write_load_session(session, rows)
        metric = self.run_tool(loads=[session])['metrics']['page_load']
        self.assertEqual(len(metric['samples']), 6)
        self.assertFalse(metric['valid'])
        self.assertIsNone(metric['summary'])
        self.assertIn('mixed URLs', metric['reason'])
        self.assertEqual(metric['by_url']['file:///u/index.html']['n'], 5)

    def test_renderer_first_seen_is_not_a_creation_event(self):
        perf = self.root / 'perf.json'
        perf.write_text(json.dumps({'samples': [{'renderer_s': 34 + i} for i in range(5)]}),
                        encoding='utf-8')
        metric = self.run_tool(perfs=[perf])['metrics']['renderer_s']
        self.assertEqual(metric['summary']['n'], 5)
        self.assertFalse(metric['valid'])
        self.assertFalse(metric['creation_valid'])

    def test_guest_wide_memory_is_observational_only(self):
        session = self.root / 'load1'
        write_load_session(session, [page(f'nav-{i}') for i in range(5)])
        hb(session)
        metric = self.run_tool(loads=[session])['metrics']['peak_memory']
        self.assertEqual(len(metric['samples']), 5)
        self.assertFalse(metric['valid'])
        self.assertTrue(metric['observational_only'])
        self.assertIn('guest-wide', metric['reason'])

    def test_missing_memory_is_absent_not_zero(self):
        session = self.root / 'load1'
        write_load_session(session, [page(f'nav-{i}') for i in range(5)])
        doc = self.run_tool(loads=[session])
        self.assertNotIn('peak_memory', doc['metrics'])


if __name__ == '__main__':
    unittest.main(verbosity=2)

"""Round-22: run the real gate entry with python.exe against the fake CDP server.

This is not a PowerShell mock: the gate is started exactly as the supervisor
starts it (python.exe + args), reads the endpoint from cdp-endpoint.txt and
executes its real decision logic.
"""
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
import socket
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
URL = 'file:///usr/share/kiosk/official/index.html'

spec = importlib.util.spec_from_file_location('fake', ROOT / 'tests/cdp_navigation_trace_v3_fake_test.py')
fake = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fake)

PY = sys.executable
GATE = ROOT / 'tests/cdp_first_nav_gate.py'


def run_gate(run_dir, timeout=40):
    args = [PY, str(GATE), '--mode', 'b', '--run', str(run_dir),
            '--out', str(Path(run_dir) / 'page-check.json'),
            '--deadline', '30', '--post-sec', '6', '--ready-sec', '10', '--timeout', '4']
    p = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    doc = json.loads((Path(run_dir) / 'page-check.json').read_text(encoding='utf-8')) if (Path(run_dir) / 'page-check.json').is_file() else {}
    return p, doc


class RealGateTest(unittest.TestCase):
    def _run(self, server):
        d = Path(tempfile.mkdtemp(prefix='r22gate-'))
        try:
            (d / 'cdp-endpoint.txt').write_text('http://127.0.0.1:%d' % server.port, encoding='utf-8')
            return run_gate(d)
        finally:
            server.close()

    def test_commit_success_and_one_send(self):
        srv = fake.FakeCdp(list_url='about:blank', content=False,
                           commit_on_navigate=True, commit_mode='new_loader')
        p, doc = self._run(srv)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(doc.get('outcome'), 'FIRST_NAV_COMMIT_OK')
        self.assertTrue((doc.get('navigate') or {}).get('request_id'))
        self.assertTrue((doc.get('navigation_commit') or {}).get('found'))
        self.assertTrue(doc.get('commit_matches_reply_loader'))
        self.assertLessEqual(doc['t0_utc'], (doc.get('navigate') or {}).get('sent_utc'), 't0 must precede the send')
        ec0 = (doc.get('end_check') or [{}])[0]
        self.assertGreaterEqual(ec0.get('issued_offset_s'), 5)
        self.assertLessEqual(ec0.get('issued_offset_s'), 10)
        self.assertLessEqual(ec0.get('end_elapsed_s'), 8.05)
        self.assertTrue(doc.get('browser_processes'), 'browser socket must return processInfo')
        self.assertFalse(doc.get('browser_probe_error'))
        self.assertTrue(any(f.get('frame') == 'F' and f.get('processId') == 612
                            for f in (doc.get('tracing_frames') or [])), doc.get('tracing_error'))
        self.assertEqual(srv.page_role_calls, 0, 'page target must not be asked for process roles')
        self.assertGreaterEqual(srv.browser_role_calls, 1)

    def test_no_commit_is_failure_with_one_send(self):
        p, doc = self._run(fake.FakeCdp(list_url='about:blank', content=False,
                                        commit_on_navigate=False))
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(doc.get('outcome'), 'CONTENT_WITHOUT_MATCHING_COMMIT')
        self.assertTrue((doc.get('navigate') or {}).get('request_id'))

    def test_no_matching_reply_is_failure_with_one_send(self):
        p, doc = self._run(fake.FakeCdp(list_url='about:blank', content=False,
                                        commit_on_navigate=True, navigate_no_reply=True))
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(doc.get('outcome'), 'NAVIGATE_NO_MATCHING_REPLY')
        self.assertTrue((doc.get('navigate') or {}).get('request_id'))

    def test_refused_endpoint_sends_nothing(self):
        s = socket.socket(); s.bind(('127.0.0.1', 0)); port = s.getsockname()[1]; s.close()
        d = Path(tempfile.mkdtemp(prefix='r22gate-'))
        (d / 'cdp-endpoint.txt').write_text('http://127.0.0.1:%d' % port, encoding='utf-8')
        p, doc = run_gate(d)
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(doc.get('outcome'), 'ENDPOINT_UNAVAILABLE')
        self.assertIsNone(doc.get('navigate'))


class AModeRealGateTest(unittest.TestCase):
    def test_a_mode_natural_content_zero_sends(self):
        srv = fake.FakeCdp(list_url=URL, content=True)
        d = Path(tempfile.mkdtemp(prefix='r23a-'))
        try:
            (d / 'cdp-endpoint.txt').write_text('http://127.0.0.1:%d' % srv.port, encoding='utf-8')
            args = [PY, str(GATE), '--mode', 'a', '--run', str(d),
                    '--out', str(Path(d) / 'page-check.json'),
                    '--deadline', '30', '--post-sec', '8', '--ready-sec', '10', '--timeout', '4']
            p = subprocess.run(args, capture_output=True, text=True, timeout=60)
            doc = json.loads((Path(d) / 'page-check.json').read_text(encoding='utf-8'))
        finally:
            srv.close()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(doc.get('outcome'), 'CONTENT_PRESENT')
        self.assertIsNone(doc.get('navigate'))
        self.assertEqual((doc.get('identity_after') or {}).get('status'), 'SAME')

    def test_a_mode_blank_stall_is_no_send(self):
        srv = fake.FakeCdp(list_url='about:blank', content=False)
        d = Path(tempfile.mkdtemp(prefix='r23a-'))
        try:
            (d / 'cdp-endpoint.txt').write_text('http://127.0.0.1:%d' % srv.port, encoding='utf-8')
            args = [PY, str(GATE), '--mode', 'a', '--run', str(d),
                    '--out', str(Path(d) / 'page-check.json'),
                    '--deadline', '20', '--post-sec', '3', '--ready-sec', '10', '--timeout', '4']
            p = subprocess.run(args, capture_output=True, text=True, timeout=60)
            doc = json.loads((Path(d) / 'page-check.json').read_text(encoding='utf-8'))
        finally:
            srv.close()
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(doc.get('outcome'), 'EMPTY_DOCUMENT_ABOUT_BLANK')
        self.assertIsNone(doc.get('navigate'))


class EndReadClassTest(unittest.TestCase):
    def _case(self, mode):
        srv = fake.FakeCdp(list_url='about:blank', content=False, commit_on_navigate=True, eval_mode=mode)
        p, doc = RealGateTest._run(self, srv)
        return p, doc

    def test_eval_error_classes(self):
        for mode, expected in (('error', 'EVAL_CDP_ERROR'), ('exception', 'EVAL_JS_EXCEPTION'),
                               ('undefined', 'EVAL_NO_VALUE'), ('timeout', 'EVAL_TIMEOUT'),
                               ('eof', ('EVAL_TRANSPORT', 'EVAL_TIMEOUT'))):
            p, doc = self._case(mode)
            ec = (doc.get('end_check') or [{}])[0]
            if isinstance(expected, tuple):
                self.assertIn(ec.get('eval_class'), expected, mode)
            else:
                self.assertEqual(ec.get('eval_class'), expected, mode)
            self.assertIn(ec.get('status'), ('NO_DOM', 'PROBE_UNUSABLE'), mode)
            self.assertEqual(doc.get('sends'), 1, mode)


class ShortWsBudgetTest(unittest.TestCase):
    def test_ws_with_half_second_left(self):
        srv = fake.FakeCdp(list_url='about:blank', content=False, commit_on_navigate=True, list_delay=3.4)
        p, doc = RealGateTest._run(self, srv)
        ec = (doc.get('end_check') or [{}])[0]
        self.assertIn(ec.get('status'), ('OK', 'BUDGET_EXHAUSTED'))
        self.assertLessEqual(ec.get('end_elapsed_s', 0), 4.2)
        self.assertEqual(doc.get('sends'), 1)


class BudgetExhaustTest(unittest.TestCase):
    def test_budget_exhausted_before_ws(self):
        srv = fake.FakeCdp(list_url='about:blank', content=False, commit_on_navigate=True, list_delay=3.75)
        p, doc = RealGateTest._run(self, srv)
        ec = (doc.get('end_check') or [{}])[0]
        self.assertEqual(ec.get('status'), 'BUDGET_EXHAUSTED')
        self.assertIn(ec.get('stage'), ('budget_before_ws', 'budget_before_frame', 'budget_before_evaluate'))
        self.assertEqual(doc.get('sends'), 1)


class AttachRetryTest(unittest.TestCase):
    def test_attach_retries_after_enable_error(self):
        srv = fake.FakeCdp(list_url='about:blank', content=False,
                           commit_on_navigate=True, enable_fail_times=1)
        p, doc = self._run(srv) if hasattr(self, '_run') else RealGateTest._run(self, srv)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(len(doc.get('attach') or []), 2)
        self.assertFalse(doc['attach'][0]['init']['Runtime.enable']['ok'])
        self.assertTrue(doc['attach'][1]['init']['Runtime.enable']['ok'])
        self.assertEqual(doc.get('outcome'), 'FIRST_NAV_COMMIT_OK')


if __name__ == '__main__':
    unittest.main()
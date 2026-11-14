"""Contract tests for the round-20 first-navigation gate (no VM)."""
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('gate', ROOT / 'tests/cdp_first_nav_gate.py')
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)

URL = 'file:///usr/share/kiosk/official/index.html'


def blank(url='about:blank', body=0, ready='complete'):
    return {'href': url, 'ready_state': ready, 'body_text_length': body,
            'body_text_trim_length': body}


class PickTargetsTest(unittest.TestCase):
    def test_unique_blank_authorises(self):
        pick = gate.pick_targets([{'type': 'page', 'id': 'A', 'url': 'about:blank'}], URL)
        self.assertEqual(pick['status'], 'UNIQUE_BLANK')
        self.assertEqual(pick['target']['id'], 'A')

    def test_two_blanks_are_ambiguous(self):
        pick = gate.pick_targets([{'type': 'page', 'id': 'A', 'url': 'about:blank'},
                                  {'type': 'page', 'id': 'B', 'url': 'about:blank'}], URL)
        self.assertEqual(pick['status'], 'AMBIGUOUS_BLANK')
        self.assertIsNone(pick['target'])

    def test_expected_page_is_not_navigated(self):
        pick = gate.pick_targets([{'type': 'page', 'id': 'A', 'url': URL}], URL)
        self.assertEqual(pick['status'], 'EXPECTED_PRESENT')

    def test_two_expected_pages_are_ambiguous(self):
        pick = gate.pick_targets([{'type': 'page', 'id': 'A', 'url': URL},
                                  {'type': 'page', 'id': 'B', 'url': URL}], URL)
        self.assertEqual(pick['status'], 'EXPECTED_AMBIGUOUS')

    def test_no_page(self):
        self.assertEqual(gate.pick_targets([{'type': 'worker'}], URL)['status'], 'NO_PAGE')


class GateDecisionTest(unittest.TestCase):
    def test_two_empty_reads_and_same_identity_allow(self):
        d = gate.gate_decision(blank(), blank(), 'SAME', 0, URL)
        self.assertTrue(d['allow'])

    def test_expected_url_empty_is_not_blank(self):
        d = gate.gate_decision(blank(URL), blank(URL), 'SAME', 0, URL)
        self.assertFalse(d['allow'])

    def test_missing_read_blocks(self):
        d = gate.gate_decision(None, blank(), 'SAME', 0, URL)
        self.assertFalse(d['allow'])

    def test_transport_failure_blocks(self):
        d = gate.gate_decision(blank(), blank(), 'SAME', 1, URL)
        self.assertFalse(d['allow'])

    def test_changed_identity_blocks(self):
        d = gate.gate_decision(blank(), blank(), 'CHANGED', 0, URL)
        self.assertFalse(d['allow'])

    def test_incomplete_ready_state_blocks(self):
        d = gate.gate_decision(blank(ready='loading'), blank(), 'SAME', 0, URL)
        self.assertFalse(d['allow'])


class EndpointHttpTest(unittest.TestCase):
    """The gate must parse a real local endpoint; only the TCP connect failed.

    A tiny stdlib HTTP server stands in for the CDP endpoint so the preflight
    can separate 'client/parse bug' from 'host->guest forward refused'.
    """

    def test_read_list_from_local_http(self):
        import json as _json
        import threading
        from http.server import BaseHTTPRequestHandler, HTTPServer

        payload = {
            '/json/version': {'Browser': 'Chrome/142', 'webSocketDebuggerUrl': 'ws://127.0.0.1:1/devtools/browser/x'},
            '/json/list': [{'type': 'page', 'id': 'A', 'url': 'about:blank', 'webSocketDebuggerUrl': 'ws://127.0.0.1:1/devtools/page/A'}],
        }

        class H(BaseHTTPRequestHandler):
            def do_GET(self):
                body = _json.dumps(payload.get(self.path, {})).encode()
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass

        srv = HTTPServer(('127.0.0.1', 0), H)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            endpoint = 'http://127.0.0.1:%d' % srv.server_port
            version, targets = gate.read_list(endpoint, 2.0)
        finally:
            srv.shutdown()
            srv.server_close()
        self.assertEqual(version['Browser'], 'Chrome/142')
        self.assertEqual(gate.pick_targets(targets, URL)['status'], 'UNIQUE_BLANK')

    def test_refused_port_is_an_error_not_a_silent_empty(self):
        import socket
        s = socket.socket()
        s.bind(('127.0.0.1', 0))
        port = s.getsockname()[1]
        s.close()
        with self.assertRaises(Exception):
            gate.read_list('http://127.0.0.1:%d' % port, 1.0)


if __name__ == '__main__':
    unittest.main()
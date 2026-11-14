"""End-to-end offline replay of cdp_navigation_trace_v3 against a fake CDP server.

Not a VM substitute: it proves the target selection, deadline plumbing, event
capture, recovery branch and output files work before spending a real boot.
"""
import base64
import hashlib
import json
import os
import shutil
import socket
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
URL = 'file:///usr/share/kiosk/official/index.html'
TITLE = '初赛指定测试页 · x-kernel + Chromium'
H1 = '“中国电子杯”赛题测试页 · 静态渲染验收'
PNG = base64.b64encode(
    b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01'
    b'\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\tIDATx\x9cc\xf8\xcf\xc0\x00'
    b'\x00\x03\x01\x01\x00\x18\xdd\x8d\xb0\x00\x00\x00\x00IEND\xaeB`\x82').decode()


def ws_frame(payload, opcode=1):
    data = payload if isinstance(payload, bytes) else payload.encode()
    n = len(data)
    if n < 126:
        header = bytes([0x80 | opcode, n])
    elif n < 65536:
        header = bytes([0x80 | opcode, 126]) + n.to_bytes(2, 'big')
    else:
        header = bytes([0x80 | opcode, 127]) + n.to_bytes(8, 'big')
    return header + data


class FakeCdp:
    def __init__(self, list_url=URL, content=False, live_url=None,
                 change_identity=False, commit_on_navigate=True,
                 title=None, h1=None, body_text=None, body_trim=None,
                 recheck_error=False, navigate_error=False,
                 commit_mode='new_loader', late_method=None, late_delay=0.0,
                 drop_evaluate_after=None, empty_expected=False,
                 missing_live_fields=False, navigate_no_reply=False, enable_fail_times=0, eval_mode=None,
                 list_delay=0.0):
        self.list_url = list_url
        self.content = content
        self.live_url = live_url or URL
        self.change_identity = change_identity
        self.commit_on_navigate = commit_on_navigate
        self.title = TITLE if title is None else title
        self.h1 = H1 if h1 is None else h1
        self.body_text = 'official static page' if body_text is None else body_text
        self.body_trim = body_trim
        self.recheck_error = recheck_error
        self.navigate_error = navigate_error
        self.commit_mode = commit_mode if commit_on_navigate else 'none'
        self.late_method = late_method
        self.late_delay = late_delay
        self.drop_evaluate_after = drop_evaluate_after
        self.empty_expected = empty_expected
        self.missing_live_fields = missing_live_fields
        self.navigate_no_reply = navigate_no_reply
        self.enable_fail_times = enable_fail_times
        self.eval_mode = eval_mode
        self.navigated = False
        self.list_delay = list_delay
        self.version_calls = 0
        self.list_calls = 0
        self.page_role_calls = 0
        self.browser_role_calls = 0
        self.navigate_calls = 0
        self.evaluate_calls = 0
        self.dropped_evaluates = 0
        self.sent_init = False
        outer = self

        class Handler(socketserver.BaseRequestHandler):
            def handle(self):
                outer.handle(self.request)

        class Server(socketserver.ThreadingTCPServer):
            allow_reuse_address = True
            daemon_threads = True

        self.server = Server(('127.0.0.1', 0), Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    def handle(self, sock):
        stream = sock.makefile('rb')
        request = stream.readline().decode('latin-1')
        headers = {}
        while True:
            line = stream.readline()
            if line in (b'\r\n', b'\n', b''):
                break
            k, v = line.decode('latin-1').split(':', 1)
            headers[k.lower().strip()] = v.strip()
        parts = request.split()
        path = parts[1] if len(parts) > 1 else '/'
        if path.startswith('/json/list') and self.list_delay and self.navigated:
            time.sleep(self.list_delay)
        if 'websocket' not in headers.get('upgrade', '').lower():
            if (self.recheck_error and path.startswith('/json/')
                    and self.version_calls > 0 and self.list_calls > 0):
                body = b'{"error":"recheck disconnected"}'
                sock.sendall(b'HTTP/1.1 500 Internal Server Error\r\nContent-Type: application/json\r\n'
                             + f'Content-Length: {len(body)}\r\nConnection: close\r\n\r\n'.encode() + body)
                return
            body = json.dumps(self.http_body(path)).encode()
            sock.sendall(b'HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n'
                         + f'Content-Length: {len(body)}\r\nConnection: close\r\n\r\n'.encode() + body)
            return
        key = headers.get('sec-websocket-key', '')
        accept = base64.b64encode(hashlib.sha1(
            (key + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode()).digest()).decode()
        sock.sendall(('HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n'
                      'Connection: Upgrade\r\nSec-WebSocket-Accept: ' + accept + '\r\n\r\n').encode())
        self.ws_loop(sock, path)

    def http_body(self, path):
        if path.startswith('/json/version'):
            self.version_calls += 1
            uid = 'uuid-2' if (self.change_identity and self.version_calls > 1) else 'uuid-1'
            return {'Browser': 'Fake/1', 'Protocol-Version': '1.3',
                    'webSocketDebuggerUrl': f'ws://127.0.0.1:{self.port}/devtools/browser/{uid}'}
        if path.startswith('/json/list'):
            self.list_calls += 1
            tid = 'TARGET999' if (self.change_identity and self.list_calls > 1) else 'TARGET123'
            return [{'id': tid, 'type': 'page', 'url': self.list_url, 'title': '',
                     'webSocketDebuggerUrl': f'ws://127.0.0.1:{self.port}/devtools/page/{tid}'}]
        return {}

    def read_frame(self, stream):
        head = stream.read(2)
        if len(head) < 2:
            raise EOFError
        opcode = head[0] & 15
        n = head[1] & 127
        if n == 126:
            n = int.from_bytes(stream.read(2), 'big')
        elif n == 127:
            n = int.from_bytes(stream.read(8), 'big')
        mask = stream.read(4) if head[1] & 128 else None
        data = stream.read(n)
        if mask:
            data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
        if opcode == 8:
            raise EOFError
        return opcode, data

    def send(self, sock, obj):
        sock.sendall(ws_frame(json.dumps(obj)))

    def live(self):
        if not self.content:
            if self.missing_live_fields:
                # A successful evaluate with omitted body fields is not an
                # explicit empty document.  The gate must not navigate on it.
                return {'href': URL, 'ready_state': 'complete'}
            if self.empty_expected:
                return {'href': URL, 'document_url': URL, 'base_uri': URL,
                        'ready_state': 'complete', 'title': TITLE,
                        'body_text_length': 0, 'body_text_trim_length': 0,
                        'body_text_prefix': '', 'body_html_length': 0,
                        'html_length': 26, 'h1_text': H1, 'h1_count': 1,
                        'content_type': 'text/html', 'visibility': 'visible',
                        'character_set': 'UTF-8', 'script_count': 0,
                        'performance_now_ms': 100.0, 'time_origin_ms': 1.0,
                        'date_now_ms': 2.0, 'nav_entries': [], 'resource_count': 0}
            return {'href': 'about:blank', 'document_url': 'about:blank',
                    'base_uri': 'about:blank', 'ready_state': 'complete', 'title': '',
                    'body_text_length': 0, 'body_text_trim_length': 0,
                    'body_text_prefix': '', 'body_html_length': 0,
                    'html_length': 26, 'h1_text': '', 'h1_count': 0,
                    'content_type': 'text/html', 'visibility': 'visible',
                    'character_set': 'UTF-8', 'script_count': 0,
                    'performance_now_ms': 100.0, 'time_origin_ms': 1.0,
                    'date_now_ms': 2.0, 'nav_entries': [], 'resource_count': 0}
        is_index = self.live_url == URL
        text = self.body_text if is_index else 'other'
        trim = self.body_trim if self.body_trim is not None else len(text.strip())
        return {'href': self.live_url, 'document_url': self.live_url, 'base_uri': self.live_url,
                'ready_state': 'complete', 'title': self.title if is_index else 'Other page',
                'body_text_length': len(text) if is_index else 10,
                'body_text_trim_length': trim if is_index else 10,
                'body_text_prefix': text[:120] if is_index else 'other',
                'body_html_length': 456, 'html_length': 789,
                'h1_text': self.h1 if is_index else 'Other',
                'h1_count': 1 if (self.h1 if is_index else 'Other') else 0,
                'content_type': 'text/html', 'visibility': 'visible',
                'character_set': 'UTF-8', 'script_count': 2,
                'performance_now_ms': 1234.0, 'time_origin_ms': 1000.0,
                'date_now_ms': 2000.0,
                'nav_entries': [{'name': self.live_url, 'type': 'navigate', 'startTime': 0.0,
                                 'duration': 12.0, 'responseEnd': 5.0,
                                 'domContentLoadedEventEnd': 10.0, 'loadEventEnd': 12.0}],
                'resource_count': 0}

    def ws_loop(self, sock, path=''):
        stream = sock.makefile('rb')
        try:
            while True:
                opcode, data = self.read_frame(stream)
                if opcode == 10:
                    continue
                msg = json.loads(data)
                method = msg.get('method')
                ident = msg.get('id')
                if self.late_method and method == self.late_method and self.late_delay > 0:
                    time.sleep(self.late_delay)
                if method == 'Runtime.enable' and self.enable_fail_times > 0:
                    self.enable_fail_times -= 1
                    self.send(sock, {'id': ident, 'error': {'code': -32000, 'message': 'enable failed once'}})
                    continue
                if method == 'Page.enable':
                    self.send(sock, {'id': ident, 'result': {}})
                    if not self.sent_init:
                        self.sent_init = True
                        self.send(sock, {'method': 'Page.lifecycleEvent', 'params': {
                            'frameId': 'F', 'loaderId': 'L1', 'name': 'init', 'timestamp': 0.5}})
                    continue
                if method == 'Runtime.evaluate' and self.navigated and self.eval_mode == 'error':
                    self.send(sock, {'id': ident, 'error': {'code': -32000, 'message': 'eval failed'}})
                    continue
                if method == 'Runtime.evaluate' and self.navigated and self.eval_mode == 'exception':
                    self.send(sock, {'id': ident, 'result': {'result': {}, 'exceptionDetails': {'text': 'boom'}}})
                    continue
                if method == 'Runtime.evaluate' and self.navigated and self.eval_mode == 'undefined':
                    self.send(sock, {'id': ident, 'result': {'result': {}}})
                    continue
                if method == 'Runtime.evaluate' and self.navigated and self.eval_mode == 'timeout':
                    continue
                if method == 'Runtime.evaluate' and self.navigated and self.eval_mode == 'eof':
                    sock.close()
                    continue
                if method == 'Runtime.evaluate':
                    if (self.drop_evaluate_after is not None
                            and self.evaluate_calls >= self.drop_evaluate_after):
                        # Simulate the per-connection relay dying: keep the
                        # socket open but never answer this read.
                        self.dropped_evaluates += 1
                        continue
                    self.evaluate_calls += 1
                    self.send(sock, {'id': ident, 'result': {'result': {
                        'type': 'object', 'value': self.live()}}})
                    continue
                if method == 'Page.getNavigationHistory':
                    entries = [{'id': 0, 'url': self.list_url, 'title': '', 'transitionType': 'typed'}]
                    self.send(sock, {'id': ident, 'result': {'currentIndex': 0, 'entries': entries}})
                    continue
                if method == 'Page.getFrameTree':
                    self.send(sock, {'id': ident, 'result': {'frameTree': {'frame': {
                        'id': 'F', 'url': self.live()['href'], 'loaderId': 'L1',
                        'mimeType': 'text/html'}}}})
                    continue
                if method == 'Page.navigate':
                    self.navigate_calls += 1
                    self.navigated = True
                    self.send(sock, {'method': 'Page.frameRequestedNavigation', 'params': {
                        'frameId': 'F', 'url': URL, 'disposition': 'currentTab'}})
                    self.send(sock, {'method': 'Page.frameStartedLoading', 'params': {'frameId': 'F'}})
                    if self.navigate_no_reply:
                        # The command was sent, but the matching reply never
                        # arrives: one attempt, then evidence and stop.
                        continue
                    if self.navigate_error:
                        self.content = True
                        self.send(sock, {'id': ident, 'error': {
                            'code': -32000, 'message': 'simulated navigate failure'}})
                        continue
                    if self.commit_mode != 'none':
                        self.content = True
                    if self.commit_mode == 'none':
                        # The counterexample: content appears without any
                        # Page.frameNavigated commit.
                        self.content = True
                    if self.commit_mode == 'new_loader':
                        self.send(sock, {'method': 'Page.frameNavigated', 'params': {'frame': {
                            'id': 'F', 'url': URL, 'loaderId': 'L2', 'mimeType': 'text/html'}}})
                        self.send(sock, {'method': 'Page.lifecycleEvent', 'params': {
                            'frameId': 'F', 'loaderId': 'L2', 'name': 'load', 'timestamp': 1.0}})
                        self.send(sock, {'method': 'Page.loadEventFired', 'params': {'timestamp': 1.0}})
                    elif self.commit_mode == 'same_loader':
                        self.send(sock, {'method': 'Page.frameNavigated', 'params': {'frame': {
                            'id': 'F', 'url': URL, 'loaderId': 'L1', 'mimeType': 'text/html'}}})
                    elif self.commit_mode == 'other_frame':
                        self.send(sock, {'method': 'Page.frameNavigated', 'params': {'frame': {
                            'id': 'G', 'url': URL, 'loaderId': 'L2', 'mimeType': 'text/html'}}})
                    self.send(sock, {'id': ident, 'result': {'frameId': 'F', 'loaderId': 'L2'}})
                    continue
                if method == 'Page.captureScreenshot':
                    self.send(sock, {'id': ident, 'result': {'data': PNG}})
                    continue
                if method == 'SystemInfo.getProcessInfo':
                    if '/devtools/page/' in path:
                        self.page_role_calls += 1
                        self.send(sock, {'id': ident, 'error': {'code': -32000, 'message': 'SystemInfo.getProcessInfo is only supported on the browser target'}})
                        continue
                    self.browser_role_calls += 1
                    self.send(sock, {'id': ident, 'result': {'processInfo': [
                        {'id': 194, 'type': 'browser', 'cpuTime': 0},
                        {'id': 612, 'type': 'renderer', 'cpuTime': 0}]}})
                    continue
                if method == 'Tracing.start':
                    self.send(sock, {'id': ident, 'result': {}})
                    self.send(sock, {'method': 'Tracing.dataCollected', 'params': {'value': [
                        {'name': 'TracingStartedInBrowser', 'args': {'data': {'frames': [
                            {'frame': 'F', 'url': URL, 'processId': 612, 'processPseudoId': '-2'}]}}}]}})
                    continue
                if method == 'Tracing.end':
                    self.send(sock, {'id': ident, 'result': {}})
                    self.send(sock, {'method': 'Tracing.tracingComplete', 'params': {}})
                    continue
                if method == 'Browser.getVersion':
                    self.send(sock, {'id': ident, 'result': {'product': 'Fake/1'}})
                    continue
                self.send(sock, {'id': ident, 'result': {}})
        except (EOFError, OSError):
            return


def run_tool(run_dir, mode, out_name='page-check.json', deadline='20', extra=None,
             observe='1', post='3', timeout='8'):
    cmd = [
        sys.executable, str(ROOT / 'tests/cdp_navigation_trace_v3.py'),
        '--run', str(run_dir), '--out', str(run_dir / out_name),
        '--mode', mode, '--deadline', deadline, '--observe-sec', observe,
        '--post-sec', post, '--timeout', timeout,
    ]
    cmd.extend(extra or [])
    return subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, timeout=60)


class FakeReplayTest(unittest.TestCase):
    def setUp(self):
        # tempfile.mkdtemp uses mode 0700; under this Windows sandbox the
        # resulting DACL is not writable by the test process.  A plain mkdir in
        # the workspace is writable and still isolated per test.
        keep = os.environ.get('NAV3_KEEP_DIR')
        if keep:
            self.run_dir = Path(keep) / self._testMethodName
            shutil.rmtree(self.run_dir, ignore_errors=True)
        else:
            self.run_dir = ROOT / 'build' / ('nav3-replay-' + uuid.uuid4().hex[:10])
        self.keep = bool(keep)
        self.run_dir.mkdir(parents=True)
        (self.run_dir / 'cdp-endpoint.txt').write_text(
            'http://127.0.0.1:' + str(0), encoding='utf-8')

    def tearDown(self):
        if not self.keep:
            shutil.rmtree(self.run_dir, ignore_errors=True)

    def _point(self, server):
        (self.run_dir / 'cdp-endpoint.txt').write_text(
            'http://127.0.0.1:' + str(server.port), encoding='utf-8')

    def test_snapshot_about_blank(self):
        server = FakeCdp()
        try:
            self._point(server)
            proc = run_tool(self.run_dir, 'snapshot')
            self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
            result = json.loads((self.run_dir / 'navigation-result.json').read_text(encoding='utf-8'))
            self.assertEqual(result['outcome'], 'EMPTY_DOCUMENT_ABOUT_BLANK')
            self.assertEqual(result['target_id'], 'TARGET123')
            self.assertEqual(result['selection']['status'], 'TARGET_SELECTED')
            self.assertIn('uuid-1', result['browser_uuid'])
            self.assertTrue(any(e['method'] == 'Page.lifecycleEvent' for e in result['events']))
            self.assertEqual(result['page']['getNavigationHistory']['result']['currentIndex'], 0)
            self.assertTrue((self.run_dir / 'navigation-summary.json').is_file())
            self.assertLessEqual((self.run_dir / 'navigation-summary.json').stat().st_size, 4096)
        finally:
            server.close()

    def test_recover_navigates_and_gets_content(self):
        server = FakeCdp()
        try:
            self._point(server)
            proc = run_tool(self.run_dir, 'recover')
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            result = json.loads((self.run_dir / 'navigation-result.json').read_text(encoding='utf-8'))
            self.assertEqual(result['outcome'], 'CONTENT_PRESENT')
            self.assertTrue(result['ok'])
            self.assertTrue(result['navigate']['loaded'])
            self.assertEqual(result['recovery']['status'], 'PASS')
            self.assertTrue(result['navigation_commit']['found'])
            self.assertEqual(result['identity_verdict'], 'SAME')
            self.assertEqual(result['identity_recheck']['action'], 'Page.navigate')
            self.assertTrue(result['identity_recheck']['after_action'])
            self.assertGreaterEqual(result['identity_recheck']['checked_at'],
                                    result['navigate']['sent_utc'])
            methods = [e['method'] for e in result['events']]
            self.assertIn('Page.frameNavigated', methods)
            self.assertIn('Page.loadEventFired', methods)
            self.assertIn('Page.frameRequestedNavigation', methods)
            self.assertTrue(result['screenshot']['ok'])
            self.assertTrue((self.run_dir / 'navigation-recover.png').is_file())
        finally:
            server.close()

    def test_missing_exact_target_never_falls_back(self):
        server = FakeCdp(list_url='file:///tmp/not-the-index.html')
        try:
            self._point(server)
            proc = run_tool(self.run_dir, 'snapshot')
            self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
            result = json.loads((self.run_dir / 'navigation-result.json').read_text(encoding='utf-8'))
            self.assertEqual(result['outcome'], 'TARGET_MISSING')
            self.assertIsNone(result['target_id'])
            self.assertFalse(result['events'])
        finally:
            server.close()

    def test_natural_ready_skips_navigate(self):
        server = FakeCdp(content=True)
        try:
            self._point(server)
            proc = run_tool(self.run_dir, 'recover')
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            result = json.loads((self.run_dir / 'navigation-result.json').read_text(encoding='utf-8'))
            self.assertEqual(result['outcome'], 'CONTENT_PRESENT')
            self.assertTrue(result['ok'])
            self.assertEqual(result['navigate']['skipped'], 'content already present')
            self.assertEqual(result['navigate']['url'], URL)
            self.assertEqual(server.navigate_calls, 0)
            self.assertEqual(result['identity_recheck']['status'], 'TARGET_SELECTED')
            self.assertEqual(result['identity_recheck']['verdict'], 'SAME')
            self.assertFalse(result['identity_recheck']['changed'])
            self.assertEqual(result['recovery']['status'], 'NOT_OBSERVED')
            self.assertEqual(result['live']['last']['live']['h1_text'], H1)
            self.assertTrue(result['readiness']['natural_ready'])
            self.assertEqual(result['navigation_gate']['status'], 'NATURAL_READY')
            self.assertEqual(result['identity_recheck']['action'], 'none')
            self.assertFalse(result['identity_recheck']['after_action'])
        finally:
            server.close()

    def test_list_url_and_live_document_mismatch(self):
        server = FakeCdp(content=True, live_url='file:///tmp/other.html')
        try:
            self._point(server)
            proc = run_tool(self.run_dir, 'snapshot')
            self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
            result = json.loads((self.run_dir / 'navigation-result.json').read_text(encoding='utf-8'))
            self.assertEqual(result['outcome'], 'OTHER_LOCATION')
            self.assertFalse(result['ok'])
            self.assertEqual(result['selection']['target']['url'], URL)
            self.assertEqual(result['live']['last']['live']['href'], 'file:///tmp/other.html')
        finally:
            server.close()

    def test_browser_uuid_or_target_change_is_rejected(self):
        server = FakeCdp(content=True, change_identity=True)
        try:
            self._point(server)
            proc = run_tool(self.run_dir, 'recover')
            self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
            result = json.loads((self.run_dir / 'navigation-result.json').read_text(encoding='utf-8'))
            self.assertEqual(result['outcome'], 'IDENTITY_CHANGED')
            self.assertFalse(result['ok'])
            self.assertTrue(result['identity_recheck']['changed'])
            self.assertIn('changed', result['identity_recheck']['reason'])
            self.assertNotEqual(result['target_id'],
                                result['identity_recheck']['target_id'])
            self.assertEqual(result['navigate']['skipped'], 'content already present')
        finally:
            server.close()

    def test_active_navigation_without_commit_is_not_success(self):
        server = FakeCdp(content=False, commit_on_navigate=False)
        try:
            self._point(server)
            proc = run_tool(self.run_dir, 'recover')
            self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
            result = json.loads((self.run_dir / 'navigation-result.json').read_text(encoding='utf-8'))
            self.assertEqual(result['outcome'], 'RECOVERY_CONTENT_WITHOUT_COMMIT')
            self.assertFalse(result['ok'])
            self.assertEqual(server.navigate_calls, 1)
            self.assertIsNone(result['navigate']['error'])
            self.assertTrue(result['navigate']['content_reached'])
            self.assertEqual(result['recovery']['status'], 'FAIL')
            self.assertFalse(result['navigation_commit']['found'])
            methods = [e['method'] for e in result['events']]
            self.assertIn('Page.frameRequestedNavigation', methods)
            self.assertNotIn('Page.frameNavigated', methods)
            self.assertGreaterEqual(result['navigate']['events_before'], 1)
        finally:
            server.close()

    def test_whitespace_body_is_not_recovery_success(self):
        server = FakeCdp(content=True, body_text='   ', body_trim=0)
        try:
            self._point(server)
            proc = run_tool(self.run_dir, 'recover')
            self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
            result = json.loads((self.run_dir / 'navigation-result.json').read_text(encoding='utf-8'))
            self.assertEqual(result['outcome'], 'EMPTY_BODY_AT_EXPECTED_URL')
            self.assertEqual(result['navigation_gate']['status'],
                             'BLOCKED_NOT_CONFIRMED_EMPTY')
            self.assertEqual(result['recovery']['status'], 'NOT_ATTEMPTED')
            self.assertEqual(server.navigate_calls, 0)
            self.assertFalse(result['ok'])
        finally:
            server.close()

    def test_missing_title_is_not_recovery_success(self):
        server = FakeCdp(content=True, title='')
        try:
            self._point(server)
            proc = run_tool(self.run_dir, 'recover')
            self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
            result = json.loads((self.run_dir / 'navigation-result.json').read_text(encoding='utf-8'))
            self.assertEqual(result['outcome'], 'TITLE_MISSING')
            self.assertEqual(result['recovery']['status'], 'NOT_ATTEMPTED')
            self.assertEqual(server.navigate_calls, 0)
            self.assertFalse(result['ok'])
        finally:
            server.close()

    def test_missing_h1_is_not_recovery_success(self):
        server = FakeCdp(content=True, h1='')
        try:
            self._point(server)
            proc = run_tool(self.run_dir, 'recover')
            self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
            result = json.loads((self.run_dir / 'navigation-result.json').read_text(encoding='utf-8'))
            self.assertEqual(result['outcome'], 'H1_MISSING')
            self.assertEqual(result['recovery']['status'], 'NOT_ATTEMPTED')
            self.assertEqual(server.navigate_calls, 0)
            self.assertFalse(result['ok'])
        finally:
            server.close()

    def test_identity_recheck_disconnect_is_unverified(self):
        server = FakeCdp(content=True, recheck_error=True)
        try:
            self._point(server)
            proc = run_tool(self.run_dir, 'snapshot')
            self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
            result = json.loads((self.run_dir / 'navigation-result.json').read_text(encoding='utf-8'))
            self.assertEqual(result['identity_recheck']['status'], 'RECHECK_ERROR')
            self.assertEqual(result['identity_verdict'], 'UNVERIFIED')
            self.assertEqual(result['outcome'], 'IDENTITY_UNVERIFIED')
            self.assertFalse(result['ok'])
        finally:
            server.close()

    def test_pre_navigation_identity_unverified_blocks_navigate(self):
        server = FakeCdp(content=False, recheck_error=True)
        try:
            self._point(server)
            proc = run_tool(self.run_dir, 'recover')
            self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
            result = json.loads((self.run_dir / 'navigation-result.json').read_text(encoding='utf-8'))
            self.assertEqual(result['identity_pre_navigate']['verdict'], 'UNVERIFIED')
            self.assertEqual(result['recovery']['status'], 'UNVERIFIED')
            self.assertEqual(result['outcome'], 'IDENTITY_UNVERIFIED')
            self.assertEqual(server.navigate_calls, 0)
            self.assertFalse(result['ok'])
        finally:
            server.close()

    def test_navigate_protocol_error_is_not_recovery_success(self):
        server = FakeCdp(content=False, navigate_error=True)
        try:
            self._point(server)
            proc = run_tool(self.run_dir, 'recover')
            self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
            result = json.loads((self.run_dir / 'navigation-result.json').read_text(encoding='utf-8'))
            self.assertEqual(result['outcome'], 'NAVIGATE_ERROR')
            self.assertEqual(result['recovery']['status'], 'FAIL')
            self.assertIsNotNone(result['navigate']['reply_error'])
            self.assertFalse(result['ok'])
        finally:
            server.close()

    def test_same_loader_or_other_frame_is_not_commit(self):
        for mode in ('same_loader', 'other_frame'):
            with self.subTest(mode=mode):
                server = FakeCdp(content=False, commit_mode=mode)
                try:
                    self._point(server)
                    proc = run_tool(self.run_dir, 'recover')
                    self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
                    result = json.loads((self.run_dir / 'navigation-result.json').read_text(
                        encoding='utf-8'))
                    self.assertEqual(result['outcome'], 'RECOVERY_CONTENT_WITHOUT_COMMIT')
                    self.assertFalse(result['navigation_commit']['found'])
                    self.assertEqual(result['recovery']['status'], 'FAIL')
                finally:
                    server.close()

    def test_natural_ready_survives_late_timeout_and_never_navigates(self):
        # Regression for the 2026-11-07 run: content was present for ten
        # samples, then the next read timed out and the old probe navigated.
        server = FakeCdp(content=True, drop_evaluate_after=1)
        try:
            self._point(server)
            proc = run_tool(self.run_dir, 'recover', observe='2.5', timeout='1')
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            result = json.loads((self.run_dir / 'navigation-result.json').read_text(encoding='utf-8'))
            self.assertTrue(result['readiness']['natural_ready'])
            self.assertGreaterEqual(result['readiness']['content_sample_count'], 1)
            self.assertTrue(result['readiness']['transport_failure'])
            self.assertEqual(result['navigation_gate']['status'], 'NATURAL_READY')
            self.assertEqual(result['recovery']['status'], 'NOT_OBSERVED')
            self.assertEqual(result['navigate']['skipped'], 'content already present')
            self.assertEqual(server.navigate_calls, 0)
            self.assertEqual(server.dropped_evaluates, 1)
            self.assertEqual(result['outcome'], 'CONTENT_PRESENT')
            self.assertTrue(result['ok'])
            self.assertFalse(result['probe_complete'])
            self.assertTrue(result['tool_timeout'])
            self.assertFalse(result['final_read']['value_present'])
        finally:
            server.close()

    def test_transport_failure_without_natural_ready_never_navigates(self):
        server = FakeCdp(content=False, drop_evaluate_after=1)
        try:
            self._point(server)
            proc = run_tool(self.run_dir, 'recover', observe='2.5', timeout='1')
            self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
            result = json.loads((self.run_dir / 'navigation-result.json').read_text(encoding='utf-8'))
            self.assertFalse(result['readiness']['natural_ready'])
            self.assertTrue(result['readiness']['transport_failure'])
            self.assertEqual(result['navigation_gate']['status'], 'STOPPED_TRANSPORT_FAILURE')
            self.assertEqual(result['recovery']['status'], 'NOT_ATTEMPTED')
            self.assertFalse(result['recovery']['navigate_attempted'])
            self.assertEqual(server.navigate_calls, 0)
            self.assertEqual(result['outcome'], 'TIMEOUT')
            self.assertFalse(result['ok'])
        finally:
            server.close()

    def test_confirmed_empty_at_expected_url_navigates_once(self):
        server = FakeCdp(empty_expected=True)
        try:
            self._point(server)
            proc = run_tool(self.run_dir, 'recover', observe='1', timeout='2')
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            result = json.loads((self.run_dir / 'navigation-result.json').read_text(encoding='utf-8'))
            self.assertEqual(result['readiness']['last_successful_sample']['class'],
                             'EMPTY_BODY_AT_EXPECTED_URL')
            self.assertEqual(result['navigation_gate']['status'], 'ALLOW_ONE_NAVIGATION')
            self.assertEqual(server.navigate_calls, 1)
            self.assertEqual(result['outcome'], 'CONTENT_PRESENT')
            self.assertEqual(result['recovery']['status'], 'PASS')
        finally:
            server.close()

    def test_identity_change_blocks_navigation_before_send(self):
        server = FakeCdp(content=False, change_identity=True)
        try:
            self._point(server)
            proc = run_tool(self.run_dir, 'recover', observe='1', timeout='2')
            self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
            result = json.loads((self.run_dir / 'navigation-result.json').read_text(encoding='utf-8'))
            self.assertEqual(result['identity_pre_navigate']['verdict'], 'CHANGED')
            self.assertEqual(result['recovery']['status'], 'FAIL')
            self.assertEqual(result['outcome'], 'IDENTITY_CHANGED')
            self.assertEqual(server.navigate_calls, 0)
        finally:
            server.close()

    def test_navigate_without_reply_is_one_attempt_and_final_recheck_after_action(self):
        server = FakeCdp(content=False, navigate_no_reply=True)
        try:
            self._point(server)
            proc = run_tool(self.run_dir, 'recover', observe='1', timeout='1')
            self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
            result = json.loads((self.run_dir / 'navigation-result.json').read_text(encoding='utf-8'))
            self.assertEqual(server.navigate_calls, 1)
            self.assertFalse(result['navigate']['reply_matched'])
            self.assertEqual(result['navigate']['timeout'], 'socket timeout')
            self.assertEqual(result['recovery']['status'], 'FAIL')
            self.assertTrue(result['recovery']['navigate_attempted'])
            self.assertEqual(result['identity_recheck']['action'], 'Page.navigate')
            self.assertTrue(result['identity_recheck']['after_action'])
            self.assertGreaterEqual(result['identity_recheck']['checked_at'],
                                    result['navigate']['sent_utc'])
            self.assertEqual(server.navigate_calls, 1)
        finally:
            server.close()

    def test_missing_live_values_do_not_trigger_navigation(self):
        server = FakeCdp(missing_live_fields=True)
        try:
            self._point(server)
            proc = run_tool(self.run_dir, 'recover', observe='1', timeout='2')
            self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
            result = json.loads((self.run_dir / 'navigation-result.json').read_text(encoding='utf-8'))
            self.assertFalse(result['readiness']['natural_ready'])
            self.assertEqual(result['navigation_gate']['status'],
                             'BLOCKED_NOT_CONFIRMED_EMPTY')
            self.assertEqual(result['recovery']['status'], 'NOT_ATTEMPTED')
            self.assertEqual(server.navigate_calls, 0)
            self.assertFalse(result['ok'])
        finally:
            server.close()

    def test_matching_reply_after_deadline_is_timeout(self):
        # The tool clamps --deadline to at least 5 s; the reply therefore has
        # to arrive later than that clamped deadline.
        server = FakeCdp(content=False, late_method='Runtime.evaluate', late_delay=6.5)
        try:
            self._point(server)
            proc = run_tool(self.run_dir, 'snapshot', deadline='5')
            self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
            result = json.loads((self.run_dir / 'navigation-result.json').read_text(encoding='utf-8'))
            self.assertEqual(result['outcome'], 'TIMEOUT')
            self.assertTrue(result['tool_timeout'])
            self.assertTrue(any(c.get('timeout') for c in result['calls']))
        finally:
            server.close()

    def test_failure_trace_does_not_overwrite_main_artifacts(self):
        server = FakeCdp(content=False)
        try:
            self._point(server)
            main = run_tool(self.run_dir, 'snapshot', 'page-check.json')
            self.assertEqual(main.returncode, 1, main.stdout + main.stderr)
            main_result = (self.run_dir / 'navigation-result.json').read_bytes()
            main_events = (self.run_dir / 'navigation-events.json').read_bytes()
            main_summary = (self.run_dir / 'navigation-summary.json').read_bytes()
            main_shot = (self.run_dir / 'navigation-snapshot.png').read_bytes()

            failure = run_tool(self.run_dir, 'snapshot', 'failure-navigation.json')
            self.assertEqual(failure.returncode, 1, failure.stdout + failure.stderr)
            self.assertTrue((self.run_dir / 'failure-navigation-result.json').is_file())
            self.assertTrue((self.run_dir / 'failure-navigation-events.json').is_file())
            self.assertTrue((self.run_dir / 'failure-navigation-samples.json').is_file())
            self.assertTrue((self.run_dir / 'failure-navigation-summary.json').is_file())
            self.assertFalse((self.run_dir / 'failure-navigation-navigation-result.json').exists())
            self.assertEqual((self.run_dir / 'navigation-result.json').read_bytes(), main_result)
            self.assertEqual((self.run_dir / 'navigation-events.json').read_bytes(), main_events)
            self.assertEqual((self.run_dir / 'navigation-summary.json').read_bytes(), main_summary)
            self.assertEqual((self.run_dir / 'navigation-snapshot.png').read_bytes(), main_shot)
            self.assertTrue((self.run_dir / 'failure-navigation-snapshot.png').is_file())
        finally:
            server.close()


if __name__ == '__main__':
    unittest.main(verbosity=2)

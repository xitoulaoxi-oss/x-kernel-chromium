"""Offline contract checks for tests/cdp_navigation_trace_v3.py."""
import importlib.util
import json
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('nav3', ROOT / 'tests/cdp_navigation_trace_v3.py')
nav3 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(nav3)

URL = 'file:///usr/share/kiosk/official/index.html'
TITLE = '初赛指定测试页 · x-kernel + Chromium'
H1 = '“中国电子杯”赛题测试页 · 静态渲染验收'


class ExactSelectionTest(unittest.TestCase):
    def test_exact_one(self):
        sel = nav3.select_exact([
            {'type': 'page', 'id': 'A', 'url': URL},
            {'type': 'page', 'id': 'B', 'url': 'about:blank'},
        ], URL)
        self.assertEqual(sel['status'], 'TARGET_SELECTED')
        self.assertEqual(sel['target']['id'], 'A')
        self.assertEqual([t['id'] for t in sel['candidates']], ['A', 'B'])

    def test_no_fallback_to_first_page(self):
        sel = nav3.select_exact([
            {'type': 'page', 'id': 'B', 'url': 'file:///tmp/other.html'},
        ], URL)
        self.assertEqual(sel['status'], 'TARGET_MISSING')
        self.assertNotIn('target', sel)

    def test_duplicate_exact_is_ambiguous(self):
        sel = nav3.select_exact([
            {'type': 'page', 'id': 'A', 'url': URL},
            {'type': 'page', 'id': 'C', 'url': URL},
        ], URL)
        self.assertEqual(sel['status'], 'TARGET_AMBIGUOUS')
        self.assertNotIn('target', sel)

    def test_non_page_is_not_selected(self):
        sel = nav3.select_exact([{'type': 'iframe', 'id': 'I', 'url': URL}], URL)
        self.assertEqual(sel['status'], 'TARGET_MISSING')


class ClassificationTest(unittest.TestCase):
    def test_about_blank(self):
        self.assertEqual(nav3.classify_live({
            'href': 'about:blank', 'ready_state': 'complete', 'title': '',
            'body_text_length': 0, 'body_text_trim_length': 0}, URL, TITLE, H1),
            'EMPTY_DOCUMENT_ABOUT_BLANK')

    def test_expected_url_empty_body(self):
        self.assertEqual(nav3.classify_live({
            'href': URL, 'ready_state': 'complete', 'title': TITLE,
            'h1_text': H1, 'h1_count': 1, 'body_text_length': 0,
            'body_text_trim_length': 0}, URL, TITLE, H1),
            'EMPTY_BODY_AT_EXPECTED_URL')

    def test_content(self):
        self.assertEqual(nav3.classify_live({
            'href': URL, 'ready_state': 'complete', 'title': TITLE,
            'h1_text': H1, 'h1_count': 1, 'body_text_length': 100,
            'body_text_trim_length': 100}, URL, TITLE, H1), 'CONTENT_PRESENT')

    def test_whitespace_only_body_is_not_content(self):
        self.assertEqual(nav3.classify_live({
            'href': URL, 'ready_state': 'complete', 'title': TITLE,
            'h1_text': H1, 'h1_count': 1, 'body_text_length': 8,
            'body_text_trim_length': 0}, URL, TITLE, H1),
            'EMPTY_BODY_AT_EXPECTED_URL')

    def test_missing_title_is_not_content(self):
        self.assertEqual(nav3.classify_live({
            'href': URL, 'ready_state': 'complete', 'title': '',
            'h1_text': H1, 'h1_count': 1, 'body_text_length': 10,
            'body_text_trim_length': 10}, URL, TITLE, H1), 'TITLE_MISSING')

    def test_wrong_title_is_not_content(self):
        self.assertEqual(nav3.classify_live({
            'href': URL, 'ready_state': 'complete', 'title': 'other',
            'h1_text': H1, 'h1_count': 1, 'body_text_length': 10,
            'body_text_trim_length': 10}, URL, TITLE, H1), 'TITLE_MISMATCH')

    def test_missing_h1_is_not_content(self):
        self.assertEqual(nav3.classify_live({
            'href': URL, 'ready_state': 'complete', 'title': TITLE,
            'h1_text': '', 'h1_count': 0, 'body_text_length': 10,
            'body_text_trim_length': 10}, URL, TITLE, H1), 'H1_MISSING')

    def test_wrong_h1_is_not_content(self):
        self.assertEqual(nav3.classify_live({
            'href': URL, 'ready_state': 'complete', 'title': TITLE,
            'h1_text': 'other', 'h1_count': 1, 'body_text_length': 10,
            'body_text_trim_length': 10}, URL, TITLE, H1), 'H1_MISMATCH')

    def test_other_location(self):
        self.assertEqual(nav3.classify_live({
            'href': 'file:///tmp/x.html', 'ready_state': 'complete',
            'title': 'x', 'body_text_length': 3}, URL, TITLE, H1), 'OTHER_LOCATION')

    def test_no_value(self):
        self.assertEqual(nav3.classify_live(None, URL, TITLE, H1), 'NO_DOCUMENT_VALUE')


class RemainingTest(unittest.TestCase):
    def test_remaining_never_negative(self):
        self.assertEqual(nav3.remaining(-1.0), 0.0)
        self.assertGreater(nav3.remaining(10_000_000_000.0), 0.0)


class ArtifactNamingTest(unittest.TestCase):
    def test_page_check_keeps_shared_names(self):
        self.assertEqual(nav3.artifact_prefix('run/page-check.json'), 'navigation')

    def test_failure_trace_is_prefixed_by_stem(self):
        self.assertEqual(nav3.artifact_prefix('run/failure-navigation.json'), 'failure-navigation')
        self.assertEqual(nav3.artifact_prefix('run/main-navigation.json'), 'main-navigation')
        self.assertNotEqual(nav3.artifact_prefix('run/failure-navigation.json'), 'navigation')


class IdentityChangeTest(unittest.TestCase):
    def test_same_uuid_and_target_is_same(self):
        verdict, why = nav3.identity_verdict('ws://b/u1', 'T1', {
            'status': 'TARGET_SELECTED', 'browser_uuid': 'ws://b/u1', 'target_id': 'T1'})
        self.assertEqual(verdict, 'SAME')
        self.assertIsNone(why)
        changed, _ = nav3.identity_change('ws://b/u1', 'T1', {
            'status': 'TARGET_SELECTED', 'browser_uuid': 'ws://b/u1', 'target_id': 'T1'})
        self.assertFalse(changed)

    def test_uuid_change_is_detected(self):
        verdict, why = nav3.identity_verdict('ws://b/u1', 'T1', {
            'status': 'TARGET_SELECTED', 'browser_uuid': 'ws://b/u2', 'target_id': 'T1'})
        self.assertEqual(verdict, 'CHANGED')
        self.assertIn('UUID', why)

    def test_target_change_is_detected(self):
        verdict, why = nav3.identity_verdict('ws://b/u1', 'T1', {
            'status': 'TARGET_SELECTED', 'browser_uuid': 'ws://b/u1', 'target_id': 'T2'})
        self.assertEqual(verdict, 'CHANGED')
        self.assertIn('target', why)

    def test_missing_target_is_a_change(self):
        verdict, _ = nav3.identity_verdict('ws://b/u1', 'T1', {'status': 'TARGET_MISSING'})
        self.assertEqual(verdict, 'CHANGED')

    def test_recheck_error_is_unverified(self):
        verdict, why = nav3.identity_verdict('ws://b/u1', 'T1', {
            'status': 'RECHECK_ERROR', 'error': 'timeout'})
        self.assertEqual(verdict, 'UNVERIFIED')
        self.assertIn('RECHECK_ERROR', why)

    def test_skipped_deadline_is_unverified(self):
        verdict, why = nav3.identity_verdict('ws://b/u1', 'T1', {
            'status': 'SKIPPED_DEADLINE'})
        self.assertEqual(verdict, 'UNVERIFIED')
        self.assertIn('SKIPPED_DEADLINE', why)


class NavigationCommitTest(unittest.TestCase):
    def test_new_loader_on_same_main_frame_is_commit(self):
        events = [
            {'method': 'Page.frameNavigated', 'frame_id': 'F', 'loader_id': 'L2', 'url': URL},
        ]
        row = nav3.navigation_commit(events, 0, 'F', 'L1', URL)
        self.assertTrue(row['found'])
        self.assertEqual(row['loader_id'], 'L2')

    def test_same_loader_is_not_a_new_commit(self):
        events = [
            {'method': 'Page.frameNavigated', 'frame_id': 'F', 'loader_id': 'L1', 'url': URL},
        ]
        self.assertFalse(nav3.navigation_commit(events, 0, 'F', 'L1', URL)['found'])

    def test_other_frame_is_not_a_commit(self):
        events = [
            {'method': 'Page.frameNavigated', 'frame_id': 'G', 'loader_id': 'L2', 'url': URL},
        ]
        self.assertFalse(nav3.navigation_commit(events, 0, 'F', 'L1', URL)['found'])

    def test_events_before_window_is_respected(self):
        events = [
            {'method': 'Page.frameNavigated', 'frame_id': 'F', 'loader_id': 'L2', 'url': URL},
        ]
        self.assertFalse(nav3.navigation_commit(events, 1, 'F', 'L1', URL)['found'])


class _FakeClock:
    """Controllable monotonic clock: only the test advances it.

    The production gate is time-based, so a wall-clock sleep makes these cases
    both slow and machine-dependent.  Advancing a fake clock inside receive()
    exercises the exact branch without relying on scheduler timing.
    """

    def __init__(self, start=1000.0):
        self.now = float(start)

    def monotonic(self):
        return self.now

    def advance(self, delta):
        self.now += float(delta)


class LateReplyTest(unittest.TestCase):
    """Three observable outcomes of the global-deadline gate.

    The round-18 review noted the old case gave a 50 ms budget while the
    production gate skips any call whose remaining budget is <= 50 ms, so the
    late-reply branch was never entered.  These tests pin the branch directly:
      1. budget exhausted before send -> skipped, nothing is sent;
      2. matching id arrives after the global deadline (or after this call's
         deadline) -> late_reply is recorded and the reply is not accepted;
      3. matching id arrives inside both budgets -> accepted.
    """

    class _Sock:
        def settimeout(self, value):
            self.timeout = value

    class _Conn:
        def __init__(self):
            self.sock = LateReplyTest._Sock()

    class _Ws:
        def __init__(self, clock, advance_s, reply):
            self.conn = LateReplyTest._Conn()
            self.clock = clock
            self.advance_s = advance_s
            self.reply = reply
            self.sent = []

        def send(self, payload):
            self.sent.append(payload)

        def receive(self):
            self.clock.advance(self.advance_s)
            return dict(self.reply)

    def _run(self, clock, budget_s, advance_s, timeout, reply):
        with mock.patch.object(nav3.time, 'monotonic', clock.monotonic):
            trace = nav3.Trace(clock.now + budget_s)
            ws = self._Ws(clock, advance_s, reply)
            result = trace.call(ws, 'Runtime.evaluate', timeout=timeout)
        return trace, ws, result

    def test_budget_exhausted_before_send_is_skipped(self):
        clock = _FakeClock()
        trace, ws, reply = self._run(clock, 0.05, 0.0, 1.0, {'id': 1, 'result': {}})
        self.assertIsNone(reply)
        self.assertEqual(ws.sent, [])
        self.assertEqual(trace.calls[-1].get('skipped'), 'global deadline')
        self.assertEqual(trace.calls[-1].get('timeout'), 'global deadline')
        self.assertTrue(any(e.get('timeout') for e in trace.failures))

    def test_matching_reply_after_global_deadline_is_timeout(self):
        clock = _FakeClock()
        trace, ws, reply = self._run(clock, 1.0, 2.0, 5.0, {'id': 1, 'result': {}})
        self.assertIsNone(reply)
        self.assertEqual(len(ws.sent), 1)
        row = trace.calls[-1]
        self.assertEqual(row.get('timeout'), 'reply arrived after deadline')
        self.assertIn('late_reply', row)
        self.assertTrue(any(e.get('timeout') for e in trace.errors))

    def test_matching_reply_after_call_deadline_is_timeout(self):
        clock = _FakeClock()
        trace, ws, reply = self._run(clock, 10.0, 0.2, 0.1, {'id': 1, 'result': {}})
        self.assertIsNone(reply)
        self.assertEqual(len(ws.sent), 1)
        self.assertIn('late_reply', trace.calls[-1])
        self.assertEqual(trace.calls[-1].get('timeout'), 'reply arrived after deadline')

    def test_matching_reply_before_deadline_is_accepted(self):
        clock = _FakeClock()
        trace, ws, reply = self._run(clock, 2.0, 0.01, 1.0, {'id': 1, 'result': {'ok': True}})
        self.assertEqual(reply['result'], {'ok': True})
        self.assertEqual(len(ws.sent), 1)
        self.assertNotIn('timeout', trace.calls[-1])


class CompactEventTest(unittest.TestCase):
    def test_frame_navigated_keeps_url(self):
        row = nav3.compact_event({'method': 'Page.frameNavigated', 'params': {'frame': {
            'id': 'F', 'url': URL, 'loaderId': 'L', 'mimeType': 'text/html'}}}, 1.25)
        self.assertEqual(row['method'], 'Page.frameNavigated')
        self.assertEqual(row['url'], URL)
        self.assertEqual(row['loader_id'], 'L')

    def test_lifecycle_keeps_name(self):
        row = nav3.compact_event({'method': 'Page.lifecycleEvent', 'params': {
            'frameId': 'F', 'loaderId': 'L', 'name': 'load', 'timestamp': 12.5}}, 2.0)
        self.assertEqual(row['name'], 'load')

    def test_frame_started_navigating_keeps_url(self):
        row = nav3.compact_event({'method': 'Page.frameStartedNavigating', 'params': {
            'frameId': 'F', 'loaderId': 'L', 'url': URL, 'navigationType': 'differentDocument'}}, 3.0)
        self.assertEqual(row['url'], URL)
        self.assertEqual(row['navigation_type'], 'differentDocument')


def content_live(body=368):
    return {
        'href': URL, 'ready_state': 'complete', 'title': TITLE,
        'h1_text': H1, 'h1_count': 1, 'body_text_length': body,
        'body_text_trim_length': body,
    }


def empty_live(href='about:blank'):
    return {
        'href': href, 'ready_state': 'complete', 'title': '',
        'h1_text': '', 'h1_count': 0, 'body_text_length': 0,
        'body_text_trim_length': 0,
    }


def sample(index, live):
    return {'label': 'at_attach' if index == 0 else 'poll', 'at_s': float(index),
            'observed_at': f'2026-11-07T00:00:0{index}+00:00', 'live': live}


class StrictEmptyTest(unittest.TestCase):
    def test_about_blank_zero_lengths_is_confirmed_empty(self):
        self.assertTrue(nav3.confirmed_empty_document(empty_live('about:blank'), URL))

    def test_expected_url_zero_lengths_is_confirmed_empty(self):
        self.assertTrue(nav3.confirmed_empty_document(empty_live(URL), URL))

    def test_missing_body_length_is_not_confirmed_empty(self):
        value = empty_live('about:blank')
        del value['body_text_length']
        self.assertFalse(nav3.confirmed_empty_document(value, URL))

    def test_missing_trim_length_is_not_confirmed_empty(self):
        value = empty_live(URL)
        del value['body_text_trim_length']
        self.assertFalse(nav3.confirmed_empty_document(value, URL))

    def test_minus_one_trim_is_not_confirmed_empty(self):
        value = empty_live(URL)
        value['body_text_trim_length'] = -1
        self.assertFalse(nav3.confirmed_empty_document(value, URL))

    def test_nonzero_body_is_not_confirmed_empty(self):
        self.assertFalse(nav3.confirmed_empty_document(content_live(1), URL))

    def test_wrong_url_is_not_confirmed_empty(self):
        self.assertFalse(nav3.confirmed_empty_document(empty_live('file:///tmp/x.html'), URL))


class ReadinessHistoryTest(unittest.TestCase):
    def summary(self, samples, failures=()):
        return nav3.summarize_readiness(samples, list(failures), URL, TITLE, H1)

    def test_content_then_timeout_keeps_natural_ready(self):
        read = self.summary([sample(0, content_live()), sample(1, None)],
                            [{'at_s': 1.0, 'timeout': 'socket timeout'}])
        self.assertTrue(read['natural_ready'])
        self.assertEqual(read['content_sample_count'], 1)
        self.assertEqual(read['first_content_at_s'], 0.0)
        self.assertEqual(read['last_successful_sample']['class'], 'CONTENT_PRESENT')
        self.assertEqual(read['last_sample_class'], 'NO_DOCUMENT_VALUE')
        self.assertTrue(read['transport_failure'])
        self.assertEqual(read['failure_count'], 1)

    def test_content_then_empty_still_keeps_natural_ready(self):
        read = self.summary([sample(0, content_live()), sample(1, empty_live())])
        self.assertTrue(read['natural_ready'])
        self.assertEqual(read['last_successful_sample']['class'],
                         'EMPTY_DOCUMENT_ABOUT_BLANK')
        self.assertFalse(read['transport_failure'])

    def test_no_content_with_failure_is_not_natural_ready(self):
        read = self.summary([sample(0, empty_live()), sample(1, None)],
                            [{'at_s': 1.0, 'timeout': 'socket timeout'}])
        self.assertFalse(read['natural_ready'])
        self.assertTrue(read['transport_failure'])
        self.assertEqual(read['last_successful_sample']['class'],
                         'EMPTY_DOCUMENT_ABOUT_BLANK')


class NavigationGateTest(unittest.TestCase):
    selection = {'status': 'TARGET_SELECTED', 'target': {'id': 'T', 'url': URL},
                 'candidates': [{'id': 'T', 'url': URL}]}

    def gate(self, read, failures=()):
        return nav3.navigation_gate(read, list(failures), self.selection, URL)

    def test_natural_ready_blocks_navigation(self):
        read = nav3.summarize_readiness(
            [sample(0, content_live()), sample(1, None)], [], URL, TITLE, H1)
        row = self.gate(read)
        self.assertFalse(row['allow'])
        self.assertEqual(row['status'], 'NATURAL_READY')

    def test_transport_failure_blocks_navigation(self):
        read = nav3.summarize_readiness(
            [sample(0, empty_live()), sample(1, None)], [], URL, TITLE, H1)
        row = self.gate(read, [{'at_s': 1.0, 'timeout': 'socket timeout'}])
        self.assertFalse(row['allow'])
        self.assertEqual(row['status'], 'STOPPED_TRANSPORT_FAILURE')

    def test_confirmed_empty_allows_one_navigation(self):
        read = nav3.summarize_readiness([sample(0, empty_live())], [], URL, TITLE, H1)
        row = self.gate(read)
        self.assertTrue(row['allow'])
        self.assertEqual(row['status'], 'ALLOW_ONE_NAVIGATION')

    def test_missing_value_does_not_allow_navigation(self):
        live = empty_live('about:blank')
        del live['body_text_length']
        read = nav3.summarize_readiness([sample(0, live)], [], URL, TITLE, H1)
        row = self.gate(read)
        self.assertFalse(row['allow'])
        self.assertEqual(row['status'], 'BLOCKED_NOT_CONFIRMED_EMPTY')

    def test_wrong_target_list_blocks_navigation(self):
        read = nav3.summarize_readiness([sample(0, empty_live())], [], URL, TITLE, H1)
        selection = {'status': 'TARGET_MISSING', 'candidates': [{'id': 'X', 'url': URL}]}
        row = nav3.navigation_gate(read, [], selection, URL)
        self.assertFalse(row['allow'])
        self.assertEqual(row['status'], 'BLOCKED_TARGET')


class SummarySizeTest(unittest.TestCase):
    def test_summary_stays_under_4k(self):
        calls = [{'method': 'Runtime.evaluate', 'reply': {'id': 1, 'result': {'result': {'value': 'x' * 500}}}}
                 for _ in range(40)]
        result = {
            'generated_at': '2026-11-07T00:00:00+00:00', 'run': 'r', 'mode': 'snapshot',
            'candidate': 'r6-rss', 'endpoint': 'http://127.0.0.1:1', 'browser_uuid': 'ws://x/y',
            'target_id': 'T', 'expected_url': URL,
            'selection': {'status': 'TARGET_SELECTED', 'target': {'url': URL, 'title': ''}, 'candidates': [1]},
            'live': {'first': {'href': 'about:blank'}, 'last': {'href': 'about:blank', 'ready_state': 'complete',
                                                                 'title': '', 'body_text_length': 0,
                                                                 'html_length': 26, 'performance_now_ms': 1,
                                                                 'nav_entries': []}},
            'page': {'getNavigationHistory': {'result': {'currentIndex': 0, 'entries': [
                {'id': i, 'url': URL, 'title': '', 'transitionType': 'link'} for i in range(10)]}},
                'getFrameTree': {'frame': {'id': 'F', 'url': 'about:blank'}}},
            'system_info': {'browser_pids': [194], 'renderer_pids': [612, 577], 'processes': [{'id': i, 'type': 'x'} for i in range(20)]},
            'events': [{'method': 'Page.lifecycleEvent', 'name': 'x'}] * 300,
            'samples': [{'live': {'x': 'y' * 100}}] * 50,
            'outcome': 'EMPTY_DOCUMENT_ABOUT_BLANK', 'ok': False, 'errors': [],
            'navigate': None, 'screenshot': {'ok': True, 'path': 'p', 'bytes': 10},
            'result_path': 'r/navigation-result.json', 'events_path': 'r/navigation-events.json',
            'samples_path': 'r/navigation-samples.json', 'deadline_s': 90,
        }
        tmp = Path('_nav3_summary_test.json')
        try:
            summary = nav3.summarize(result, tmp)
            self.assertLessEqual(len(tmp.read_bytes()), 4096)
            self.assertEqual(summary['outcome'], 'EMPTY_DOCUMENT_ABOUT_BLANK')
        finally:
            if tmp.exists():
                tmp.unlink()


if __name__ == '__main__':
    unittest.main(verbosity=2)

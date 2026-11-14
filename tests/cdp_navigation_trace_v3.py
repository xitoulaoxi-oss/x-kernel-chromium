"""Bounded, same-target navigation trace for the x-kernel page stall.

Differences from cdp_route_diagnostic_v2.py:
  * exact expected-URL target selection, no fallback to pages[0];
  * one browser UUID and one page target ID are carried through every row;
  * the remaining global deadline is propagated to every HTTP/WebSocket I/O;
  * HTTP /json/list metadata and the live document are reported separately;
  * Page.getNavigationHistory, Page.getFrameTree, lifecycle/navigation events,
    a live-document sample timeline and an optional one-shot Page.navigate retry.

Standard library only.  The tool never edits a page; `--mode recover` performs
exactly one navigation of the same target to the expected URL.
"""
from __future__ import annotations

import argparse
import base64
import datetime
import importlib.util
import json
import socket
import time
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('probe', ROOT / 'host/page_probe.py')
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)

INDEX = 'file:///usr/share/kiosk/official/index.html'
EXPECTED_TITLE = '初赛指定测试页 · x-kernel + Chromium'
EXPECTED_H1 = '“中国电子杯”赛题测试页 · 静态渲染验收'
SNAPSHOT_EXPR = r'''(() => {
 const navs = performance.getEntriesByType('navigation').map(e => ({
   name: e.name, type: e.type, startTime: e.startTime, duration: e.duration,
   responseEnd: e.responseEnd, domContentLoadedEventEnd: e.domContentLoadedEventEnd,
   loadEventEnd: e.loadEventEnd
 }));
 const res = performance.getEntriesByType('resource');
 return {
   href: location.href, document_url: document.URL, base_uri: document.baseURI,
   ready_state: document.readyState, title: document.title,
   body_text_length: document.body ? document.body.innerText.length : -1,
   body_text_trim_length: document.body ? document.body.innerText.trim().length : -1,
   body_text_prefix: document.body ? document.body.innerText.slice(0, 120) : '',
   body_html_length: document.body ? document.body.innerHTML.length : -1,
   html_length: document.documentElement ? document.documentElement.innerHTML.length : -1,
   h1_text: document.querySelector('h1') ? document.querySelector('h1').innerText : '',
   h1_count: document.querySelectorAll('h1').length,
   content_type: document.contentType, visibility: document.visibilityState,
   character_set: document.characterSet,
   script_count: document.scripts ? document.scripts.length : -1,
   performance_now_ms: performance.now(), time_origin_ms: performance.timeOrigin,
   date_now_ms: Date.now(), nav_entries: navs, resource_count: res.length
 };
})()'''


def iso_now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def remaining(deadline):
    return max(0.0, deadline - time.monotonic())


def local_http_json(endpoint, path, timeout):
    u = urllib.parse.urlsplit(endpoint)
    if u.scheme != 'http' or u.hostname not in ('127.0.0.1', 'localhost', '::1'):
        raise ValueError('CDP endpoint must be local http://localhost:port')
    conn = probe.http.client.HTTPConnection(u.hostname, u.port or 80, timeout=timeout)
    try:
        conn.request('GET', path, headers={'Connection': 'close'})
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError(f'{path} returned {response.status}')
        return json.loads(response.read(4 * 1024 * 1024))
    finally:
        conn.close()


def select_exact(targets, expected_url):
    """Exact URL only; 0/1/many is explicit and never falls back."""
    pages = [t for t in targets if t.get('type') == 'page']
    matches = [t for t in pages if t.get('url') == expected_url]
    base = {'expected_url': expected_url, 'matches': matches, 'candidates': pages}
    if not matches:
        base.update(status='TARGET_MISSING', reason=f'no page target with url {expected_url}')
        return base
    if len(matches) > 1:
        base.update(status='TARGET_AMBIGUOUS', reason=f'{len(matches)} page targets with url {expected_url}')
        return base
    base.update(status='TARGET_SELECTED', target=matches[0])
    return base


def artifact_prefix(out_path):
    """Shared files keep the historical navigation-* names; every other
    invocation is isolated by its --out stem.  In particular a failure-site
    trace must never overwrite the first trace's result, events, samples,
    summary or screenshot."""
    stem = Path(out_path).stem
    return 'navigation' if stem == 'page-check' else stem


def identity_recheck(endpoint, expected_url, timeout):
    """Best-effort re-read of /json/version and /json/list after attach.

    A changed browser UUID or page target ID means the rows below belong to a
    different browser/target than the one selected at the start.  A transport
    failure is recorded as UNVERIFIED, not silently treated as unchanged.
    """
    row = {'checked_at': iso_now(), 'status': 'UNVERIFIED',
           'browser_uuid': None, 'target_id': None, 'candidate_count': None}
    if timeout <= 0.05:
        row.update(status='SKIPPED_DEADLINE')
        return row
    try:
        version = local_http_json(endpoint, '/json/version', timeout)
        targets = local_http_json(endpoint, '/json/list', timeout)
        selection = select_exact(targets, expected_url)
        row['browser_uuid'] = (version or {}).get('webSocketDebuggerUrl')
        row['status'] = selection.get('status')
        row['candidate_count'] = len(selection.get('candidates') or [])
        if selection.get('target'):
            row['target_id'] = selection['target'].get('id')
    except Exception as exc:  # noqa: BLE001 - the recheck is evidence, not a gate
        row.update(status='RECHECK_ERROR', error=f'{type(exc).__name__}: {exc}')
    return row


def identity_verdict(initial_uuid, initial_target, recheck):
    """Return (SAME|CHANGED|UNVERIFIED, reason).

    A transport failure or a skipped recheck is UNVERIFIED, never SAME.  The
    caller must refuse a recovery pass on UNVERIFIED even when the document text
    looks correct.
    """
    status = (recheck or {}).get('status')
    if status in ('UNVERIFIED', 'RECHECK_ERROR', 'SKIPPED_DEADLINE'):
        return 'UNVERIFIED', f'recheck unavailable: {status}'
    if status != 'TARGET_SELECTED':
        return 'CHANGED', f'target recheck status {status}'
    if recheck.get('browser_uuid') != initial_uuid:
        return 'CHANGED', 'browser UUID changed'
    if recheck.get('target_id') != initial_target:
        return 'CHANGED', 'page target ID changed'
    return 'SAME', None


def identity_change(initial_uuid, initial_target, recheck):
    """Backward-compatible bool wrapper; UNVERIFIED is not a change but is not
    a pass either. Callers that gate recovery must use identity_verdict()."""
    verdict, why = identity_verdict(initial_uuid, initial_target, recheck)
    return verdict == 'CHANGED', why


def classify_live(value, expected_url, expected_title=None, expected_h1=None):
    """Classify the live document with explicit title/h1/body requirements.

    CONTENT_PRESENT is only returned when the actual URL and readyState match,
    the body contains non-whitespace text, and the specified title/h1 are
    present.  Whitespace-only bodies never pass.
    """
    if not isinstance(value, dict):
        return 'NO_DOCUMENT_VALUE'
    href = value.get('href')
    body_len = value.get('body_text_length')
    trim_len = value.get('body_text_trim_length')
    if trim_len is None:
        prefix = value.get('body_text_prefix')
        trim_len = len(prefix.strip()) if isinstance(prefix, str) else (-1 if body_len is None else body_len)
    title = (value.get('title') or '').strip()
    h1 = (value.get('h1_text') or '').strip()
    h1_count = value.get('h1_count')
    if h1_count is None:
        h1_count = 1 if h1 else 0
    exp_title = (expected_title or '').strip()
    exp_h1 = (expected_h1 or '').strip()

    if href == expected_url:
        if value.get('ready_state') != 'complete':
            return 'CONTENT_INCOMPLETE'
        if body_len is None or body_len <= 0 or trim_len <= 0:
            return 'EMPTY_BODY_AT_EXPECTED_URL'
        if exp_title and title != exp_title:
            return 'TITLE_MISMATCH' if title else 'TITLE_MISSING'
        if not exp_title and not title:
            return 'TITLE_MISSING'
        if exp_h1 and (h1_count is None or h1_count <= 0 or h1 != exp_h1):
            return 'H1_MISMATCH' if h1 else 'H1_MISSING'
        if not exp_h1 and (h1_count is None or h1_count <= 0 or not h1):
            return 'H1_MISSING'
        return 'CONTENT_PRESENT'
    if href == 'about:blank' and (body_len is None or body_len <= 0 or trim_len <= 0):
        return 'EMPTY_DOCUMENT_ABOUT_BLANK'
    if href != expected_url:
        return 'OTHER_LOCATION'
    return 'CONTENT_INCOMPLETE'


def confirmed_empty_document(value, expected_url):
    """True only for a successful read that explicitly reports an empty body.

    Missing body fields, -1 sentinels and transport failures are not empty
    documents.  Both a complete about:blank and the expected URL with a
    zero-length body qualify; anything else does not authorize navigation.
    """
    if not isinstance(value, dict):
        return False
    if value.get('ready_state') != 'complete':
        return False
    body = value.get('body_text_length')
    trim = value.get('body_text_trim_length')
    for length in (body, trim):
        if isinstance(length, bool) or not isinstance(length, int) or length < 0:
            return False
    href = value.get('href')
    if href not in ('about:blank', expected_url):
        return False
    return body == 0 and trim == 0


def summarize_readiness(samples, failures, expected_url, expected_title=None, expected_h1=None):
    """Keep the historical fact that the page was seen ready.

    The last sample is not the verdict: a later timeout must not erase an
    earlier CONTENT_PRESENT sample.  Transport failures are reported separately
    because they are never evidence of an empty live document.
    """
    rows = samples or []
    content = []
    last_success = None
    for row in rows:
        live = row.get('live') if isinstance(row, dict) else None
        cls = classify_live(live, expected_url, expected_title, expected_h1)
        compact = {
            'label': row.get('label') if isinstance(row, dict) else None,
            'at_s': row.get('at_s') if isinstance(row, dict) else None,
            'observed_at': row.get('observed_at') if isinstance(row, dict) else None,
            'class': cls,
        }
        if cls == 'CONTENT_PRESENT':
            content.append(compact)
        if isinstance(live, dict):
            last_success = dict(compact)
            last_success['live'] = live
    last_row = rows[-1] if rows else None
    last_class = classify_live(last_row.get('live') if isinstance(last_row, dict) else None,
                               expected_url, expected_title, expected_h1)
    failure_rows = [f for f in (failures or []) if isinstance(f, dict)]
    return {
        'natural_ready': bool(content),
        'content_sample_count': len(content),
        'first_content_at_s': content[0]['at_s'] if content else None,
        'first_content_observed_at': content[0]['observed_at'] if content else None,
        'last_content_at_s': content[-1]['at_s'] if content else None,
        'last_successful_sample': last_success,
        'last_sample_class': last_class,
        'sample_count': len(rows),
        'transport_failure': bool(failure_rows),
        'failure_count': len(failure_rows),
        'first_failure_at_s': failure_rows[0].get('at_s') if failure_rows else None,
        'last_failure_at_s': failure_rows[-1].get('at_s') if failure_rows else None,
    }


def navigation_gate(readiness, failures, selection, expected_url):
    """Decide whether exactly one recovery navigation may be sent.

    Precedence matters: a natural-ready observation is a historical fact and
    always wins over later empty/failed samples.  Any transport failure stops
    the flow.  Only the latest successful read of a strictly confirmed empty
    document, an exact target listing, and a later SAME identity recheck may
    authorize the one navigation.
    """
    readiness = readiness or {}
    if readiness.get('natural_ready'):
        return {
            'status': 'NATURAL_READY',
            'allow': False,
            'reason': 'content was observed naturally; Page.navigate is not authorized',
        }
    if failures or readiness.get('transport_failure'):
        return {
            'status': 'STOPPED_TRANSPORT_FAILURE',
            'allow': False,
            'reason': 'a CDP read failed; a transport failure is not empty-document evidence',
        }
    status = (selection or {}).get('status')
    target = (selection or {}).get('target') or {}
    if status != 'TARGET_SELECTED' or target.get('url') != expected_url:
        return {
            'status': 'BLOCKED_TARGET',
            'allow': False,
            'reason': f'target listing is {status}, not one exact expected index',
        }
    last = readiness.get('last_successful_sample') or {}
    live = last.get('live')
    if not isinstance(live, dict):
        return {
            'status': 'BLOCKED_NO_SUCCESSFUL_READ',
            'allow': False,
            'reason': 'no successful live-document read is available',
        }
    if not confirmed_empty_document(live, expected_url):
        return {
            'status': 'BLOCKED_NOT_CONFIRMED_EMPTY',
            'allow': False,
            'reason': ('latest successful read is '
                       f"{last.get('class')}; it is not an explicit empty document"),
        }
    return {
        'status': 'ALLOW_ONE_NAVIGATION',
        'allow': True,
        'reason': 'latest successful read is an explicit empty document at the exact target',
        'latest_successful_at_s': last.get('at_s'),
        'latest_successful_class': last.get('class'),
    }


def navigation_commit(events, events_before, main_frame_id, initial_loader_id, expected_url):
    """Find a new-loader commit on the same main frame after Page.navigate.

    A content frame is not a navigation commit.  The commit must be a
    Page.frameNavigated for the selected main frame with a loaderId different
    from the pre-navigation loader and the expected URL.
    """
    rows = list(events or [])[max(0, int(events_before or 0)):]
    commits = []
    for row in rows:
        if row.get('method') != 'Page.frameNavigated':
            continue
        if row.get('frame_id') != main_frame_id:
            continue
        loader = row.get('loader_id')
        if not loader or loader == initial_loader_id:
            continue
        if row.get('url') != expected_url:
            continue
        commits.append(row)
    last = commits[-1] if commits else {}
    return {
        'found': bool(commits),
        'count': len(commits),
        'main_frame_id': main_frame_id,
        'initial_loader_id': initial_loader_id,
        'loader_id': last.get('loader_id'),
        'url': last.get('url'),
        'at_s': last.get('at_s'),
    }


def compact_event(message, at_s):
    method = message.get('method')
    params = message.get('params') or {}
    row = {'at_s': round(at_s, 3), 'method': method}
    if method == 'Page.frameNavigated':
        frame = params.get('frame') or {}
        row.update(frame_id=frame.get('id'), url=frame.get('url'), loader_id=frame.get('loaderId'),
                   parent_id=frame.get('parentId'), mime_type=frame.get('mimeType'))
    elif method == 'Page.frameStartedNavigating':
        row.update(url=params.get('url'), frame_id=params.get('frameId'),
                   loader_id=params.get('loaderId'), navigation_type=params.get('navigationType'))
    elif method == 'Page.frameAttached':
        row.update(frame_id=params.get('frameId'), parent_frame_id=params.get('parentFrameId'))
    elif method == 'Page.frameDetached':
        row.update(frame_id=params.get('frameId'), reason=params.get('reason'))
    elif method == 'Page.documentOpened':
        frame = params.get('frame') or {}
        row.update(frame_id=frame.get('id'), url=frame.get('url'), loader_id=frame.get('loaderId'))
    elif method == 'Page.frameStartedLoading' or method == 'Page.frameStoppedLoading':
        row.update(frame_id=params.get('frameId'))
    elif method == 'Page.frameRequestedNavigation':
        row.update(frame_id=params.get('frameId'), url=params.get('url'),
                   disposition=params.get('disposition'))
    elif method == 'Page.navigatedWithinDocument':
        row.update(frame_id=params.get('frameId'), url=params.get('url'), navigation_type=params.get('navigationType'))
    elif method == 'Page.lifecycleEvent':
        row.update(frame_id=params.get('frameId'), loader_id=params.get('loaderId'),
                   name=params.get('name'), timestamp=params.get('timestamp'))
    elif method in ('Page.loadEventFired', 'Page.domContentEventFired'):
        row.update(timestamp=params.get('timestamp'))
    elif method == 'Inspector.targetCrashed':
        row.update(status=params.get('status'), error_code=params.get('errorCode'))
    elif method == 'Runtime.executionContextCreated':
        ctx = params.get('context') or {}
        row.update(context_id=ctx.get('id'), origin=ctx.get('origin'), name=ctx.get('name'),
                   aux_data=ctx.get('auxData'))
    elif method == 'Runtime.consoleAPICalled':
        args = []
        for arg in (params.get('args') or [])[:4]:
            args.append(arg.get('value', arg.get('description')))
        row.update(log_type=params.get('type'), args=args)
    return row


class Trace:
    def __init__(self, deadline):
        self.deadline = deadline
        self.started = time.monotonic()
        self.calls = []
        self.events = []
        self.samples = []
        self.errors = []
        self.failures = []
        self.next_id = 1
        self.dropped_events = 0
        self.max_events = 500

    def event(self, message):
        if len(self.events) >= self.max_events:
            self.dropped_events += 1
            return
        self.events.append(compact_event(message, time.monotonic() - self.started))

    def call(self, ws, method, params=None, session=None, timeout=8.0):
        rem = remaining(self.deadline)
        row = {'method': method, 'session': session, 'at_s': round(time.monotonic() - self.started, 3)}
        if rem <= 0.05:
            row.update(skipped='global deadline', timeout='global deadline')
            self.calls.append(row)
            self.failures.append({'method': method, 'at_s': row['at_s'],
                                  'timeout': row['timeout']})
            return None
        ident = self.next_id
        self.next_id += 1
        message = {'id': ident, 'method': method, 'params': params or {}}
        if session:
            message['sessionId'] = session
        call_deadline = min(timeout, rem)
        try:
            ws.conn.sock.settimeout(call_deadline)
            start = time.monotonic()
            ws.send(json.dumps(message).encode())
            while True:
                reply = ws.receive()
                now = time.monotonic()
                if reply.get('method'):
                    self.event(reply)
                if reply.get('id') == ident:
                    # A matching reply that arrives after this call's deadline
                    # (or after the global deadline) is a timeout, not success.
                    if remaining(self.deadline) <= 0 or (now - start) > call_deadline:
                        row.update(seconds=round(now - start, 3),
                                   timeout='reply arrived after deadline',
                                   late_reply=reply)
                        self.calls.append(row)
                        self.errors.append({'method': method, 'timeout': row['timeout']})
                        self.failures.append({'method': method, 'at_s': row['at_s'],
                                              'timeout': row['timeout']})
                        return None
                    row['seconds'] = round(now - start, 3)
                    row['reply'] = reply
                    self.calls.append(row)
                    return reply
                if remaining(self.deadline) <= 0:
                    row.update(timeout='global deadline')
                    self.calls.append(row)
                    self.errors.append({'method': method, 'timeout': row['timeout']})
                    self.failures.append({'method': method, 'at_s': row['at_s'],
                                          'timeout': row['timeout']})
                    return None
        except EOFError as exc:
            row['timeout'] = 'socket EOF'
            row['error'] = f'EOFError: {exc}'
            self.calls.append(row)
            self.errors.append({'method': method, 'error': row['error']})
            self.failures.append({'method': method, 'at_s': row['at_s'], 'error': row['error']})
            return None
        except (socket.timeout, TimeoutError) as exc:
            row['timeout'] = 'socket timeout'
            row['error'] = f'{type(exc).__name__}: {exc}'
            row['seconds'] = round(time.monotonic() - start, 3) if 'start' in locals() else None
            self.calls.append(row)
            self.errors.append({'method': method, 'timeout': row['timeout']})
            self.failures.append({'method': method, 'at_s': row['at_s'],
                                  'timeout': row['timeout']})
            return None
        except Exception as exc:  # noqa: BLE001 - every transport failure is evidence
            row['error'] = f'{type(exc).__name__}: {exc}'
            row['seconds'] = round(time.monotonic() - start, 3) if 'start' in locals() else None
            if 'timed out' in str(exc).lower():
                row['timeout'] = 'transport timeout'
            self.calls.append(row)
            self.errors.append({'method': method, 'error': row['error']})
            self.failures.append({'method': method, 'at_s': row['at_s'],
                                  'timeout': row.get('timeout'), 'error': row['error']})
            return None

    def evaluate(self, ws, expression, timeout=8.0):
        reply = self.call(ws, 'Runtime.evaluate',
                          {'expression': expression, 'returnByValue': True, 'awaitPromise': False},
                          timeout=timeout)
        if not reply:
            return None
        if 'error' in reply or (reply.get('result') or {}).get('exceptionDetails'):
            self.errors.append({'method': 'Runtime.evaluate', 'reply': reply.get('error') or reply.get('result')})
            return None
        result = (reply.get('result') or {}).get('result') or {}
        return result.get('value')

    def sample(self, ws, label, timeout=8.0):
        before = len(self.failures)
        value = self.evaluate(ws, SNAPSHOT_EXPR, timeout=timeout)
        if value is None and len(self.failures) == before:
            # A successful transport carrying no usable value is still a failed
            # read for the navigation gate.
            self.failures.append({'method': 'Runtime.evaluate',
                                  'at_s': round(time.monotonic() - self.started, 3),
                                  'error': 'no live value'})
        row = {'label': label, 'at_s': round(time.monotonic() - self.started, 3),
               'observed_at': iso_now(), 'live': value}
        self.samples.append(row)
        return value

    def poll(self, ws, seconds, stop_on_content, expected_url, timeout=8.0):
        end = time.monotonic() + max(0.0, seconds)
        while time.monotonic() < end and remaining(self.deadline) > 0.2:
            before = len(self.failures)
            value = self.sample(ws, 'poll', timeout=timeout)
            if len(self.failures) > before:
                # The transport is no longer trustworthy; stop before any
                # navigation decision can turn this failure into empty evidence.
                return False
            if stop_on_content and classify_live(value, expected_url) == 'CONTENT_PRESENT':
                return True
            time.sleep(min(1.0, max(0.0, end - time.monotonic())))
        return False

    def screenshot(self, ws, out_png):
        if remaining(self.deadline) < 5:
            return {'ok': False, 'skipped': 'global deadline'}
        reply = self.call(ws, 'Page.captureScreenshot', {'format': 'png'}, timeout=10)
        data = ((reply or {}).get('result') or {}).get('data')
        if not data:
            return {'ok': False, 'error': 'no screenshot data'}
        raw = base64.b64decode(data)
        Path(out_png).write_bytes(raw)
        return {'ok': True, 'path': str(out_png), 'bytes': len(raw)}


def summarize(result, summary_path):
    readiness = result.get('readiness_after') or result.get('readiness') or {}
    last_success = readiness.get('last_successful_sample') or {}
    if isinstance(last_success.get('live'), dict):
        live = last_success['live']
        live_source_at = last_success.get('at_s')
        live_source_class = last_success.get('class')
        live_source = 'last_successful_read'
    else:
        last_row = (result.get('live') or {}).get('last') or {}
        live = last_row.get('live') if isinstance(last_row.get('live'), dict) else last_row
        live_source_at = last_row.get('at_s')
        live_source_class = None
        live_source = 'last_sample'
    first_row = (result.get('live') or {}).get('first') or {}
    first_live = first_row.get('live') if isinstance(first_row.get('live'), dict) else first_row
    readiness_summary = {
        'natural_ready': readiness.get('natural_ready'),
        'content_sample_count': readiness.get('content_sample_count'),
        'first_content_at_s': readiness.get('first_content_at_s'),
        'last_content_at_s': readiness.get('last_content_at_s'),
        'last_successful_class': (readiness.get('last_successful_sample') or {}).get('class'),
        'last_successful_at_s': (readiness.get('last_successful_sample') or {}).get('at_s'),
        'last_sample_class': readiness.get('last_sample_class'),
        'sample_count': readiness.get('sample_count'),
        'transport_failure': readiness.get('transport_failure'),
        'failure_count': readiness.get('failure_count'),
        'first_failure_at_s': readiness.get('first_failure_at_s'),
    }
    hist = ((result.get('page') or {}).get('getNavigationHistory') or {}).get('result') or {}
    entries = hist.get('entries') or []
    hist_call = next((c for c in reversed(result.get('calls') or [])
                      if c.get('method') == 'Page.getNavigationHistory'), {})
    samples = result.get('samples') or []
    summary = {
        'schema': 'xk-navigation-trace/3',
        'generated_at': result.get('generated_at'),
        'run': result.get('run'),
        'mode': result.get('mode'),
        'candidate': result.get('candidate'),
        'endpoint': result.get('endpoint'),
        'browser_uuid': result.get('browser_uuid'),
        'target_id': result.get('target_id'),
        'expected_url': result.get('expected_url'),
        'expected_title': result.get('expected_title'),
        'expected_h1': result.get('expected_h1'),
        'selection_status': (result.get('selection') or {}).get('status'),
        'http_metadata': {
            'list_url': ((result.get('selection') or {}).get('target') or {}).get('url'),
            'list_title': ((result.get('selection') or {}).get('target') or {}).get('title'),
            'candidate_count': len((result.get('selection') or {}).get('candidates') or []),
        },
        'live_document': {
            'href': live.get('href'), 'document_url': live.get('document_url'),
            'base_uri': live.get('base_uri'), 'ready_state': live.get('ready_state'),
            'title': live.get('title'), 'h1_text': live.get('h1_text'),
            'h1_count': live.get('h1_count'),
            'body_text_length': live.get('body_text_length'),
            'body_text_trim_length': live.get('body_text_trim_length'),
            'html_length': live.get('html_length'), 'content_type': live.get('content_type'),
            'script_count': live.get('script_count'), 'visibility': live.get('visibility'),
            'performance_now_ms': live.get('performance_now_ms'),
            'nav_entries': len(live.get('nav_entries') or []),
            'first_href': first_live.get('href'),
            'source': live_source,
            'source_at_s': live_source_at,
            'source_class': live_source_class,
        },
        'navigation_history': {
            'seconds': hist_call.get('seconds'), 'reply_id': hist_call.get('reply', {}).get('id')
            if isinstance(hist_call.get('reply'), dict) else None,
            'current_index': hist.get('currentIndex'), 'entries': [
                {'id': e.get('id'), 'url': e.get('url'), 'title': e.get('title'),
                 'transition_type': e.get('transitionType')} for e in entries[:5]],
        },
        'frame_tree': result.get('page', {}).get('getFrameTree'),
        'navigation_history_after': (result.get('page', {}).get('getNavigationHistoryAfter') or {}).get('entries', [])[:5],
        'system_info': ({k: (result.get('system_info') or {}).get(k)
                         for k in ('ok', 'browser_pids', 'renderer_pids')}
                        if result.get('system_info') else None),
        'event_count': len(result.get('events') or []),
        'event_methods': sorted({e.get('method') for e in (result.get('events') or [])})[:12],
        'navigation_events': [e for e in (result.get('events') or [])
                              if e.get('method') in ('Page.frameStartedNavigating', 'Page.frameNavigated',
                                                     'Page.frameRequestedNavigation', 'Page.lifecycleEvent',
                                                     'Page.loadEventFired', 'Page.frameStartedLoading',
                                                     'Page.frameStoppedLoading')][:8],
        'sample_count': len(samples),
        'sample_span_s': round((samples[-1].get('at_s', 0) - samples[0].get('at_s', 0)), 2) if samples else 0,
        'outcome': result.get('outcome'),
        'ok': result.get('ok'),
        'tool_timeout': result.get('tool_timeout'),
        'probe_complete': result.get('probe_complete'),
        'readiness': readiness_summary,
        'final_read': result.get('final_read'),
        'navigation_gate': result.get('navigation_gate'),
        'navigate': result.get('navigate'),
        'navigation_commit': result.get('navigation_commit'),
        'recovery': result.get('recovery'),
        'identity_verdict': result.get('identity_verdict'),
        'identity_pre_navigate': result.get('identity_pre_navigate'),
        'identity_recheck': result.get('identity_recheck'),
        'screenshot': result.get('screenshot'),
        'errors': (result.get('errors') or [])[:10],
        'raw_files': {
            'result': str(result.get('result_path')),
            'events': str(result.get('events_path')),
            'samples': str(result.get('samples_path')),
        },
        'deadline_s': result.get('deadline_s'),
    }
    text = json.dumps(summary, ensure_ascii=False, indent=2)
    if len(text.encode('utf-8')) > 4096:
        summary['navigation_events'] = summary['navigation_events'][:4]
        summary.pop('frame_tree', None)
        summary.pop('navigation_history', None)
        summary['errors'] = [{'stage': e.get('stage'), 'error': str(e.get('error'))[:160]}
                             for e in (summary.get('errors') or [])[:3]]
        text = json.dumps(summary, ensure_ascii=False, indent=2)
    if len(text.encode('utf-8')) > 4096:
        summary['http_metadata'] = {'list_url': ((result.get('selection') or {}).get('target') or {}).get('url'),
                                    'candidate_count': len((result.get('selection') or {}).get('candidates') or [])}
        summary['event_methods'] = summary['event_methods'][:5]
        text = json.dumps(summary, ensure_ascii=False, indent=2)
    if len(text.encode('utf-8')) > 4096:
        summary['navigation_events'] = summary.get('navigation_events', [])[:2]
        summary['errors'] = [{'stage': e.get('stage'), 'error': str(e.get('error'))[:120]}
                             for e in (summary.get('errors') or [])[:2]]
        summary['frame_tree'] = None
        summary['navigation_history'] = None
        summary['navigation_history_after'] = None
        summary['system_info'] = None
        navigate = summary.get('navigate') or {}
        summary['navigate'] = {k: navigate.get(k) for k in
                               ('url', 'skipped', 'error', 'reply_error', 'timeout',
                                'content_reached', 'loaded') if k in navigate}
        recheck = summary.get('identity_recheck') or {}
        summary['identity_recheck'] = {k: recheck.get(k) for k in
                                       ('status', 'verdict', 'changed', 'reason',
                                        'browser_uuid', 'target_id') if k in recheck}
        recovery = summary.get('recovery') or {}
        summary['recovery'] = {k: recovery.get(k) for k in
                               ('status', 'reason', 'navigate_attempted') if k in recovery}
        shot = summary.get('screenshot') or {}
        summary['screenshot'] = {k: shot.get(k) for k in
                                 ('ok', 'bytes', 'skipped', 'error') if k in shot}
        live = summary.get('live_document') or {}
        summary['live_document'] = {k: live.get(k) for k in
                                    ('href', 'ready_state', 'title', 'h1_text', 'h1_count',
                                     'body_text_length', 'body_text_trim_length', 'html_length')
                                    if k in live}
        text = json.dumps(summary, ensure_ascii=False, indent=2)
    if len(text.encode('utf-8')) > 4096:
        for key in ('navigation_events', 'event_methods', 'errors', 'http_metadata',
                    'frame_tree', 'navigation_history', 'navigation_history_after',
                    'system_info'):
            summary.pop(key, None)
        summary['recovery'] = {'status': (summary.get('recovery') or {}).get('status')}
        summary['navigate'] = {'skipped': (summary.get('navigate') or {}).get('skipped')}
        text = json.dumps(summary, ensure_ascii=False, indent=2)
    Path(summary_path).write_bytes(text.encode('utf-8'))
    return summary


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', required=True, help='run directory containing cdp-endpoint.txt')
    ap.add_argument('--out', required=True, help='full result copy, normally page-check.json')
    ap.add_argument('--mode', choices=['snapshot', 'recover'], default='snapshot')
    ap.add_argument('--expected-url', default='')
    ap.add_argument('--expected-title', default=EXPECTED_TITLE)
    ap.add_argument('--expected-h1', default=EXPECTED_H1)
    ap.add_argument('--deadline', type=float, default=90.0)
    ap.add_argument('--observe-sec', type=float, default=6.0)
    ap.add_argument('--post-sec', type=float, default=45.0)
    ap.add_argument('--timeout', type=float, default=8.0)
    args = ap.parse_args()

    run = Path(args.run)
    out = Path(args.out)
    deadline = time.monotonic() + max(5.0, args.deadline)
    trace = Trace(deadline)
    result = {
        'schema': 'xk-navigation-trace/3', 'generated_at': iso_now(),
        'run': str(run), 'mode': args.mode, 'candidate': 'r6-rss',
        'expected_url': args.expected_url or INDEX,
        'expected_title': args.expected_title,
        'expected_h1': args.expected_h1,
        'deadline_s': args.deadline,
        'endpoint': None, 'browser_uuid': None, 'target_id': None,
        'selection': None, 'http_metadata': None, 'page': {}, 'system_info': None,
        'samples': trace.samples, 'events': trace.events, 'calls': trace.calls,
        'errors': trace.errors, 'outcome': 'NOT_STARTED', 'ok': False,
        'tool_timeout': False,
    }
    expected = result['expected_url']
    expected_title = result['expected_title']
    expected_h1 = result['expected_h1']
    # Every invocation owns a distinct set of side files.  Only page-check uses
    # the historical navigation-* names; a failure-site re-run is prefixed by
    # its --out stem so it cannot overwrite the first trace's result, events,
    # samples, summary or screenshot.
    prefix = artifact_prefix(out)
    result_path = run / f'{prefix}-result.json'
    events_path = run / f'{prefix}-events.json'
    samples_path = run / f'{prefix}-samples.json'
    summary_path = run / f'{prefix}-summary.json'
    result['result_path'] = str(result_path)
    result['events_path'] = str(events_path)
    result['samples_path'] = str(samples_path)

    try:
        endpoint = (run / 'cdp-endpoint.txt').read_text(encoding='utf-8-sig').strip()
        result['endpoint'] = endpoint

        try:
            version = local_http_json(endpoint, '/json/version', min(args.timeout, remaining(deadline)))
            result['http_metadata'] = {'version': version, 'observed_at': iso_now()}
            result['browser_uuid'] = (version or {}).get('webSocketDebuggerUrl')
        except Exception as exc:  # noqa: BLE001
            result['errors'].append({'stage': 'json/version', 'error': str(exc)})
            version = None

        targets = []
        try:
            targets = local_http_json(endpoint, '/json/list', min(args.timeout, remaining(deadline)))
            result['http_metadata']['list'] = targets
            result['http_metadata']['list_observed_at'] = iso_now()
        except Exception as exc:  # noqa: BLE001
            result['errors'].append({'stage': 'json/list', 'error': str(exc)})

        selection = select_exact(targets, expected)
        result['selection'] = selection
        target = selection.get('target')
        if not target or not result.get('browser_uuid'):
            result['outcome'] = selection.get('status') if target is None else 'NO_BROWSER_UUID'
            raise SystemExit(1)
        result['target_id'] = target.get('id')

        browser_ws = probe.WebSocket(endpoint, urllib.parse.urlsplit(result['browser_uuid']).path, args.timeout)
        try:
            trace.call(browser_ws, 'Browser.getVersion', timeout=args.timeout)
            info = trace.call(browser_ws, 'SystemInfo.getProcessInfo', timeout=args.timeout)
            if info:
                processes = ((info.get('result') or {}).get('processInfo')) or []
                result['system_info'] = {
                    'ok': bool(processes),
                    'browser_pids': [p.get('id') for p in processes if p.get('type') == 'browser'],
                    'renderer_pids': [p.get('id') for p in processes if p.get('type') == 'renderer'],
                    'processes': processes,
                }
            trace.call(browser_ws, 'Target.getTargets', timeout=args.timeout)
        finally:
            browser_ws.close()

        target_ws_url = target.get('webSocketDebuggerUrl')
        if not target_ws_url:
            result['outcome'] = 'NO_TARGET_WEBSOCKET'
            raise SystemExit(1)
        wsurl = urllib.parse.urlsplit(target_ws_url)
        page_ws = probe.WebSocket(endpoint, wsurl.path + (('?' + wsurl.query) if wsurl.query else ''), args.timeout)
        try:
            for method in ('Page.enable', 'Runtime.enable', 'Log.enable', 'Performance.enable'):
                trace.call(page_ws, method, timeout=args.timeout)
            value = trace.sample(page_ws, 'at_attach', timeout=args.timeout)
            if value is None:
                result['readiness'] = summarize_readiness(
                    trace.samples, trace.failures, expected, expected_title, expected_h1)
                result['tool_timeout'] = any(c.get('timeout') for c in trace.calls)
                result['outcome'] = 'TIMEOUT' if result['tool_timeout'] else 'PAGE_UNRESPONSIVE'
                raise SystemExit(1)

            hist = trace.call(page_ws, 'Page.getNavigationHistory', timeout=args.timeout)
            hist_call = next((c for c in reversed(trace.calls)
                              if c.get('method') == 'Page.getNavigationHistory'), {})
            result['page']['getNavigationHistory'] = {
                'seconds': hist_call.get('seconds'),
                'result': ((hist or {}).get('result') or {}),
                'error': hist_call.get('error'),
                'reply_id': (hist or {}).get('id'),
            }
            frames = trace.call(page_ws, 'Page.getFrameTree', timeout=args.timeout)
            frame_tree = ((frames or {}).get('result') or {}).get('frameTree')
            result['page']['getFrameTree'] = frame_tree
            main_frame = (frame_tree or {}).get('frame') or {}
            main_frame_id = main_frame.get('id')
            initial_loader_id = main_frame.get('loaderId')
            result['page']['main_frame'] = {'id': main_frame_id, 'loader_id': initial_loader_id}

            trace.poll(page_ws, args.observe_sec, stop_on_content=False,
                       expected_url=expected, timeout=args.timeout)
            readiness = summarize_readiness(
                trace.samples, trace.failures, expected, expected_title, expected_h1)
            result['readiness'] = readiness
            if readiness['natural_ready']:
                # A natural-ready observation is a historical fact.  A later
                # timeout may make the probe incomplete, but it cannot undo it.
                result['outcome'] = 'CONTENT_PRESENT'
            elif readiness['transport_failure']:
                result['outcome'] = ('TIMEOUT' if any(c.get('timeout') for c in trace.calls)
                                     else 'TRANSPORT_FAILURE')
            else:
                result['outcome'] = readiness['last_sample_class']

            if args.mode == 'recover':
                gate = navigation_gate(readiness, trace.failures, result.get('selection'), expected)
                result['navigation_gate'] = gate
                if gate['status'] == 'NATURAL_READY':
                    result['navigate'] = {'skipped': 'content already present',
                                          'url': expected,
                                          'events_before': len(trace.events),
                                          'sent_utc': None, 'reply_matched': False}
                    result['recovery'] = {
                        'status': 'NOT_OBSERVED',
                        'reason': 'content was observed naturally; Page.navigate was not exercised',
                        'navigate_skipped': True,
                        'navigate_attempted': False,
                    }
                elif not gate['allow']:
                    result['navigate'] = {'skipped': gate['status'],
                                          'url': expected,
                                          'events_before': len(trace.events),
                                          'sent_utc': None, 'reply_matched': False}
                    result['recovery'] = {
                        'status': 'NOT_ATTEMPTED',
                        'reason': gate['reason'],
                        'navigate_attempted': False,
                        'gate': gate['status'],
                    }
                else:
                    events_before = len(trace.events)
                    precheck = identity_recheck(endpoint, expected,
                                                min(args.timeout, remaining(trace.deadline)))
                    pre_verdict, pre_why = identity_verdict(result.get('browser_uuid'),
                                                            result.get('target_id'), precheck)
                    precheck['verdict'] = pre_verdict
                    precheck['changed'] = (pre_verdict == 'CHANGED')
                    precheck['reason'] = pre_why
                    precheck['phase'] = 'pre_navigation'
                    result['identity_pre_navigate'] = precheck
                    if pre_verdict != 'SAME':
                        result['navigate'] = {'skipped': 'identity ' + pre_verdict,
                                              'url': expected,
                                              'events_before': events_before,
                                              'sent_utc': None, 'reply_matched': False}
                        result['recovery'] = {
                            'status': 'UNVERIFIED' if pre_verdict == 'UNVERIFIED' else 'FAIL',
                            'reason': f'pre-navigation identity {pre_verdict}: {pre_why}',
                            'identity': pre_verdict,
                            'navigate_attempted': False,
                        }
                        result['outcome'] = ('IDENTITY_UNVERIFIED'
                                             if pre_verdict == 'UNVERIFIED' else 'IDENTITY_CHANGED')
                    else:
                        nav_request_id = trace.next_id
                        sent_utc = iso_now()
                        nav = trace.call(page_ws, 'Page.navigate', {'url': expected},
                                         timeout=args.timeout)
                        completed_utc = iso_now()
                        nav_call = next((c for c in reversed(trace.calls)
                                         if c.get('method') == 'Page.navigate'), {})
                        reply_error = (nav or {}).get('error') if isinstance(nav, dict) else None
                        nav_timeout = nav_call.get('timeout')
                        reply_matched = bool(nav) and not reply_error and not nav_timeout
                        result['navigate'] = {
                            'url': expected,
                            'request_id': nav_request_id,
                            'seconds': nav_call.get('seconds'),
                            'result': ((nav or {}).get('result') or {}),
                            'error': nav_call.get('error'),
                            'reply_error': reply_error,
                            'timeout': nav_timeout,
                            'events_before': events_before,
                            'sent_utc': sent_utc,
                            'completed_utc': completed_utc,
                            'reply_matched': reply_matched,
                        }
                        if reply_error or nav_timeout or not reply_matched:
                            result['recovery'] = {
                                'status': 'FAIL',
                                'reason': ('Page.navigate protocol error: ' + str(reply_error)
                                           if reply_error else 'Page.navigate did not return a matching reply'),
                                'navigate_attempted': True,
                                'reply_matched': False,
                            }
                            result['outcome'] = 'NAVIGATE_ERROR' if reply_error else 'TIMEOUT'
                            result['tool_timeout'] = bool(nav_timeout)
                        else:
                            reached = trace.poll(page_ws, args.post_sec, stop_on_content=True,
                                                 expected_url=expected, timeout=args.timeout)
                            commit = navigation_commit(trace.events, events_before, main_frame_id,
                                                       initial_loader_id, expected)
                            result['navigation_commit'] = commit
                            final_live = trace.samples[-1].get('live') if trace.samples else None
                            block = classify_live(final_live, expected, expected_title, expected_h1)
                            if commit.get('found') and block == 'CONTENT_PRESENT':
                                result['recovery'] = {
                                    'status': 'PASS',
                                    'reason': 'same main frame has a new loader commit and content',
                                    'navigate_attempted': True,
                                }
                                result['outcome'] = 'CONTENT_PRESENT'
                            elif block == 'CONTENT_PRESENT' and not commit.get('found'):
                                result['recovery'] = {
                                    'status': 'FAIL',
                                    'reason': ('content present but no new-loader commit on the '
                                               'same main frame'),
                                    'navigate_attempted': True,
                                }
                                result['outcome'] = 'RECOVERY_CONTENT_WITHOUT_COMMIT'
                            elif not commit.get('found'):
                                result['recovery'] = {
                                    'status': 'FAIL',
                                    'reason': 'no matching loader commit and no complete content',
                                    'navigate_attempted': True,
                                }
                                result['outcome'] = 'RECOVERY_NO_COMMIT'
                            else:
                                result['recovery'] = {
                                    'status': 'FAIL',
                                    'reason': 'commit observed but page semantics are incomplete',
                                    'navigate_attempted': True,
                                }
                                result['outcome'] = block
                            result['navigate']['content_reached'] = reached
                            result['navigate']['loaded'] = reached
                            hist2 = trace.call(page_ws, 'Page.getNavigationHistory', timeout=args.timeout)
                            result['page']['getNavigationHistoryAfter'] = ((hist2 or {}).get('result') or {})
                            frames2 = trace.call(page_ws, 'Page.getFrameTree', timeout=args.timeout)
                            result['page']['getFrameTreeAfter'] = ((frames2 or {}).get('result') or {}).get('frameTree')

            readiness_after = summarize_readiness(
                trace.samples, trace.failures, expected, expected_title, expected_h1)
            result['readiness_after'] = readiness_after
            final_row = trace.samples[-1] if trace.samples else None
            final_class = readiness_after['last_sample_class']
            result['final_read'] = {
                'at_s': final_row.get('at_s') if isinstance(final_row, dict) else None,
                'observed_at': final_row.get('observed_at') if isinstance(final_row, dict) else None,
                'class': final_class,
                'value_present': bool(isinstance(final_row, dict)
                                      and isinstance(final_row.get('live'), dict)),
                'transport_failure': readiness_after['transport_failure'],
            }
            result['probe_complete'] = bool(not readiness_after['transport_failure']
                                            and result['final_read']['value_present'])
            recovery_status = (result.get('recovery') or {}).get('status')
            if args.mode == 'snapshot':
                if readiness_after['natural_ready']:
                    result['outcome'] = 'CONTENT_PRESENT'
                elif readiness_after['transport_failure']:
                    result['outcome'] = ('TIMEOUT' if any(c.get('timeout') for c in trace.calls)
                                         else 'TRANSPORT_FAILURE')
                else:
                    result['outcome'] = final_class
            elif recovery_status in ('PASS', 'NOT_OBSERVED'):
                if readiness_after['natural_ready'] or recovery_status == 'PASS':
                    result['outcome'] = 'CONTENT_PRESENT'
                else:
                    result['outcome'] = final_class

            # Screenshot first, then re-read the endpoint identity so the
            # recheck really is the last evidence step.  A different browser
            # UUID/target ID, or an unavailable recheck, invalidates the row
            # even when the document text looks correct.
            png = run / f'{prefix}-{args.mode}.png'
            try:
                shot = trace.screenshot(page_ws, png)
            except Exception as exc:  # noqa: BLE001 - the final identity check must still run
                shot = {'ok': False, 'error': f'{type(exc).__name__}: {exc}'}
            result['screenshot'] = shot

            recheck = identity_recheck(endpoint, expected,
                                       min(args.timeout, remaining(trace.deadline)))
            verdict, why = identity_verdict(result.get('browser_uuid'),
                                            result.get('target_id'), recheck)
            recheck['verdict'] = verdict
            recheck['changed'] = (verdict == 'CHANGED')
            recheck['reason'] = why
            nav_row = result.get('navigate') or {}
            action_at = nav_row.get('sent_utc')
            recheck['phase'] = 'final_after_action'
            recheck['action'] = 'Page.navigate' if action_at else 'none'
            recheck['action_at_utc'] = action_at
            recheck['after_action'] = bool(action_at)
            recheck['executed_at'] = recheck.get('checked_at')
            result['identity_recheck'] = recheck
            result['identity_verdict'] = verdict
            if verdict != 'SAME':
                if (result.get('recovery') or {}).get('status') == 'PASS':
                    result['recovery']['status'] = ('UNVERIFIED' if verdict == 'UNVERIFIED' else 'FAIL')
                    result['recovery']['reason'] = f'final identity {verdict}: {why}'
                result['outcome'] = ('IDENTITY_UNVERIFIED'
                                     if verdict == 'UNVERIFIED' else 'IDENTITY_CHANGED')
                result['ok'] = False
            elif readiness.get('natural_ready'):
                # The page was observed ready before any action; the late probe
                # failure is reported in probe_complete/final_read, not as page
                # failure.  Post-navigation content must not mask a failed
                # navigation commit (readiness_after is deliberately not used).
                result['ok'] = True
            else:
                result['ok'] = (result.get('outcome') == 'CONTENT_PRESENT'
                                and (result.get('recovery') or {}).get('status') != 'FAIL')
        finally:
            page_ws.close()
    except SystemExit:
        pass
    except Exception as exc:  # noqa: BLE001
        result['errors'].append({'stage': 'trace', 'error': f'{type(exc).__name__}: {exc}'})
        result['outcome'] = 'TOOL_ERROR'
    finally:
        result['live'] = {'first': (trace.samples[0] if trace.samples else None),
                          'last': (trace.samples[-1] if trace.samples else None)}
        result['events'] = trace.events
        result['calls'] = trace.calls
        result['errors'] = trace.errors
        result['failures'] = trace.failures
        result['tool_timeout'] = any(c.get('timeout') for c in trace.calls)
        if 'readiness' not in result:
            result['readiness'] = summarize_readiness(
                trace.samples, trace.failures, expected, expected_title, expected_h1)
        result['events_dropped_over_cap'] = trace.dropped_events
        result['finished_at'] = iso_now()

    events_path.write_text(json.dumps(trace.events, ensure_ascii=False, indent=2), encoding='utf-8')
    samples_path.write_text(json.dumps(trace.samples, ensure_ascii=False, indent=2), encoding='utf-8')
    result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    summary = summarize(result, summary_path)
    print(json.dumps(summary, ensure_ascii=True))
    return 0 if result.get('ok') is True else 1


if __name__ == '__main__':
    raise SystemExit(main())

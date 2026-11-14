"""Round-20 first-navigation gate (protocol B) and A observation.

Difference from cdp_navigation_trace_v3.py:
  * B launches Chromium at about:blank and sends the specified page only after
    the endpoint exists, exactly one initial page target is verifiable, two
    bounded live reads both report an empty about:blank document, and the
    browser UUID / target ID / main frame are re-checked unchanged;
  * A never sends a navigation: it observes the index-launched browser with the
    same tool and the same poll/classify code;
  * the Page.navigate reply (request id, frameId, loaderId) is stored next to
    the subsequent Page.frameNavigated commit so the two can be joined;
  * every I/O carries the remaining global deadline.
Standard library only; no page mutation except the single gated navigation in B.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import time
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('nav3', ROOT / 'tests/cdp_navigation_trace_v3.py')
nav3 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(nav3)

INDEX = 'file:///usr/share/kiosk/official/index.html'


def iso_now():
    return nav3.iso_now()


def pick_targets(targets, expected_url):
    """Pure target decision for the gate.

    Returns a dict; only UNIQUE_BLANK authorises protocol B's first navigation.
    EXPECTED_PRESENT means the page is already at the index (natural start).
    """
    pages = [t for t in (targets or []) if (t or {}).get('type') == 'page']
    expected = [t for t in pages if t.get('url') == expected_url]
    blank = [t for t in pages if t.get('url') in ('about:blank', '')]
    if len(expected) > 1:
        status = 'EXPECTED_AMBIGUOUS'
    elif len(expected) == 1:
        status = 'EXPECTED_PRESENT'
    elif len(blank) > 1:
        status = 'AMBIGUOUS_BLANK'
    elif len(blank) == 1:
        status = 'UNIQUE_BLANK'
    elif pages:
        status = 'OTHER_PAGE'
    else:
        status = 'NO_PAGE'
    return {'status': status, 'expected_count': len(expected), 'blank_count': len(blank),
            'page_count': len(pages),
            'target': (expected[0] if len(expected) == 1 else (blank[0] if len(blank) == 1 else None)),
            'candidates': pages}


def empty_read(value, expected_url):
    """A gate read passes only for a complete empty about:blank document."""
    if not nav3.confirmed_empty_document(value, expected_url):
        return False, 'not a confirmed empty document'
    if (value or {}).get('href') != 'about:blank':
        return False, 'document is not about:blank'
    return True, None


def gate_decision(read1, read2, identity, failures_delta, expected_url):
    ok1, why1 = empty_read(read1, expected_url)
    ok2, why2 = empty_read(read2, expected_url)
    reasons = []
    if not ok1:
        reasons.append('read1: ' + str(why1))
    if not ok2:
        reasons.append('read2: ' + str(why2))
    if failures_delta:
        reasons.append('transport failures during gate reads')
    if identity != 'SAME':
        reasons.append('identity ' + str(identity))
    return {'allow': not reasons, 'reasons': reasons, 'identity': identity}


def browser_process_list(endpoint, browser_uuid, deadline, timeout):
    """Ask SystemInfo on the *browser* target WebSocket.

    Chromium rejects SystemInfo.getProcessInfo on a page target with -32000
    ("only supported on the browser target"), so the gate keeps its page
    WebSocket for DOM/frame work and opens this separate short-lived socket
    only for the process-role list.
    """
    if not browser_uuid:
        return None, 'no browser uuid'
    try:
        u = urllib.parse.urlsplit(browser_uuid)
        ws = nav3.probe.WebSocket(endpoint, u.path, timeout)
        try:
            trace = nav3.Trace(time.monotonic() + max(5.0, nav3.remaining(deadline)))
            reply = trace.call(ws, 'SystemInfo.getProcessInfo', timeout=timeout)
            if not reply or reply.get('error'):
                return None, str((reply or {}).get('error'))
            return ((reply.get('result') or {}).get('processInfo')), None
        finally:
            try:
                ws.close()
            except Exception:  # noqa: BLE001
                pass
    except Exception as exc:  # noqa: BLE001
        return None, f'{type(exc).__name__}: {exc}'


def _new_page_socket(endpoint, target, timeout):
    u = urllib.parse.urlsplit(target.get('webSocketDebuggerUrl') or '')
    if not u.path:
        raise RuntimeError('target has no websocket path')
    return nav3.probe.WebSocket(endpoint, u.path + (('?' + u.query) if u.query else ''), timeout)


def collect_trace_socket(endpoint, target, deadline, timeout=5.0):
    """One bounded trace on its own page WebSocket.

    The observation socket is never reused here: a timed-out read poisons that
    stream, and reusing it was exactly how R26 lost the trace.  Replies and
    asynchronous dataCollected events share one receive loop, so an event that
    arrives before its reply is still counted.
    """
    frames = []
    rec = {'attempted': True, 'start_reply': None, 'end_reply': None,
           'events': 0, 'complete': False, 'error': None}
    ws = None
    try:
        budget = max(1.0, min(timeout, nav3.remaining(deadline) - 0.3))
        ws = _new_page_socket(endpoint, target, budget)
        tr = nav3.Trace(deadline)
        tr.call(ws, 'Page.enable', timeout=min(2.0, budget))
        ident = 1
        body = {'id': ident, 'method': 'Tracing.start',
                'params': {'categories': 'disabled-by-default-devtools.timeline', 'transferMode': 'ReportEvents'}}
        ws.send(json.dumps(body).encode())
        end = time.monotonic() + min(3.0, max(1.0, nav3.remaining(deadline) - 1.0))
        while time.monotonic() < end and rec['start_reply'] is None:
            msg = ws.receive()
            if not isinstance(msg, dict):
                continue
            if msg.get('id') == ident:
                rec['start_reply'] = msg
                break
            if msg.get('method') == 'Tracing.dataCollected':
                rec['events'] += 1
                for ev in (msg.get('params') or {}).get('value') or []:
                    if ev.get('name') == 'TracingStartedInBrowser':
                        frames.extend((((ev.get('args') or {}).get('data') or {}).get('frames') or []))
            elif msg.get('method') == 'Tracing.tracingComplete':
                rec['complete'] = True
        if rec['start_reply'] is None:
            rec['error'] = 'start reply missing'
            return rec, frames
        if isinstance(rec['start_reply'], dict) and rec['start_reply'].get('error'):
            rec['error'] = 'start failed'
            return rec, frames
        ident2 = 2
        ws.send(json.dumps({'id': ident2, 'method': 'Tracing.end'}).encode())
        end2 = time.monotonic() + min(4.0, max(1.0, nav3.remaining(deadline) - 0.2))
        while time.monotonic() < end2:
            msg = ws.receive()
            if not isinstance(msg, dict):
                continue
            if msg.get('id') == ident2:
                rec['end_reply'] = msg
            elif msg.get('method') == 'Tracing.dataCollected':
                rec['events'] += 1
                for ev in (msg.get('params') or {}).get('value') or []:
                    if ev.get('name') == 'TracingStartedInBrowser':
                        frames.extend((((ev.get('args') or {}).get('data') or {}).get('frames') or []))
            elif msg.get('method') == 'Tracing.tracingComplete':
                rec['complete'] = True
                break
        if not rec['complete'] and not rec['error']:
            rec['error'] = 'tracingComplete missing'
    except Exception as exc:  # noqa: BLE001 - one timeout ends collection
        rec['error'] = f'{type(exc).__name__}: {exc}'
    finally:
        if ws is not None:
            try:
                ws.close()
            except Exception:  # noqa: BLE001
                pass
    return rec, frames


def last_valid_sample(trace):
    for row in reversed(trace.samples):
        if row.get('live') is not None:
            return row
    return None


def diagnostic_reconnect(result, expected, deadline, timeout):
    """One read-only reconnect after the observation socket died."""
    rec = {'attempted': True, 'at_utc': iso_now(), 'status': None,
           'old_browser_uuid': result.get('browser_uuid'), 'old_target_id': result.get('target_id'),
           'new_browser_uuid': None, 'new_target_id': None, 'frame': None, 'loader_id': None,
           'dom_read': None, 'error': None}
    ws = None
    try:
        call_deadline = locals().get('call_deadline') or (time.monotonic() + min(8.0, max(2.0, timeout)))
        budget = max(0.5, min(timeout, call_deadline - time.monotonic(), nav3.remaining(deadline)))
        version, targets = read_list(result['endpoint'], budget)
        rec['new_browser_uuid'] = (version or {}).get('webSocketDebuggerUrl')
        pick = pick_targets(targets or [], expected)
        rec['selection'] = pick.get('status')
        target = pick.get('target') or {}
        rec['new_target_id'] = target.get('id')
        if (rec['new_browser_uuid'] != rec['old_browser_uuid'] or
                rec['new_target_id'] != rec['old_target_id']):
            rec['status'] = 'IDENTITY_CHANGED'
            return rec
        ws = _new_page_socket(result['endpoint'], target, min(3.0, budget))
        tr = nav3.Trace(deadline)
        tree = tr.call(ws, 'Page.getFrameTree', timeout=min(2.0, budget))
        frame = (((tree or {}).get('result') or {}).get('frameTree') or {}).get('frame') or {}
        rec['frame'] = frame.get('id')
        rec['loader_id'] = frame.get('loaderId')
        rec['frame_url'] = frame.get('url')
        rec['dom_read'] = tr.evaluate(ws, 'document.readyState + "|" + location.href', timeout=min(2.0, budget))
        rec['status'] = 'OK'
    except Exception as exc:  # noqa: BLE001
        rec['status'] = 'PROBE_UNUSABLE'
        rec['error'] = f'{type(exc).__name__}: {exc}'
    finally:
        if ws is not None:
            try:
                ws.close()
            except Exception:  # noqa: BLE001
                pass
    result.setdefault('reconnect', []).append(rec)
    return rec


def read_list(endpoint, timeout):
    version = nav3.local_http_json(endpoint, '/json/version', timeout)
    targets = nav3.local_http_json(endpoint, '/json/list', timeout)
    return version, targets


def read_list_deadline(endpoint, call_deadline, timeout_cap):
    """Two HTTP requests against one absolute monotonic deadline.

    Each request gets only the time still left, so a slow first request can
    never hand the second one a fresh full budget.
    """
    def rem():
        return max(0.2, min(timeout_cap, call_deadline - time.monotonic()))
    version = nav3.local_http_json(endpoint, '/json/version', rem())
    targets = nav3.local_http_json(endpoint, '/json/list', rem())
    return version, targets


def identity_check(endpoint, uuid, target_id, expected_url, timeout):
    row = {'checked_at': iso_now(), 'status': 'UNVERIFIED', 'browser_uuid': None,
           'target_id': None, 'selection': None}
    if timeout <= 0.05:
        row['status'] = 'SKIPPED_DEADLINE'
        return row
    try:
        version, targets = read_list(endpoint, timeout)
        row['browser_uuid'] = (version or {}).get('webSocketDebuggerUrl')
        pick = pick_targets(targets, expected_url)
        row['selection'] = pick['status']
        row['target_id'] = (pick.get('target') or {}).get('id')
    except Exception as exc:  # noqa: BLE001
        row.update(status='RECHECK_ERROR', error=f'{type(exc).__name__}: {exc}')
        return row
    if row['browser_uuid'] != uuid:
        row['status'] = 'CHANGED'
        row['reason'] = 'browser UUID changed'
    elif row['target_id'] != target_id:
        row['status'] = 'CHANGED'
        row['reason'] = 'page target ID changed'
    elif row['selection'] not in ('UNIQUE_BLANK', 'EXPECTED_PRESENT'):
        row['status'] = 'CHANGED'
        row['reason'] = 'target list state ' + str(row['selection'])
    else:
        row['status'] = 'SAME'
    return row


def _atomic_json(path, value):
    path = Path(path)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + chr(10), encoding='utf-8')
    os.replace(tmp, path)


def end_check(result, expected, deadline, timeout=8.0):
    """Pre-registered end read on a NEW page socket.

    R29's sparse end read reused an idle socket and got EOF, while the dense
    arm had no shared end check.  This path verifies browser UUID, target and
    main frame on the fresh socket, records the loader, then takes one full DOM
    sample inside a fixed budget.  The start sample can never stand in for it.
    """
    issued_m = time.monotonic()
    call_deadline = time.monotonic() + min(8.0, max(2.0, timeout))
    rec = {'attempted': True, 'status': None, 'started_utc': iso_now(), 'issued_epoch': time.time(),
           'issued_monotonic': issued_m, 'deadline_epoch': result.get('observe_deadline_epoch'), 'browser_uuid': None,
           'target_id': None, 'frame': None, 'loader_id': None, 'frame_url': None,
           'dom': None, 'error': None}
    ws = None
    tr = None
    rec['stage'] = 'http'
    try:
        call_deadline = locals().get('call_deadline') or (time.monotonic() + min(8.0, max(2.0, timeout)))
        budget = max(0.5, min(timeout, call_deadline - time.monotonic(), nav3.remaining(deadline)))
        ver, targets = read_list_deadline(result['endpoint'], call_deadline, timeout)
        rec['browser_uuid'] = (ver or {}).get('webSocketDebuggerUrl')
        pick = pick_targets(targets or [], expected)
        target = pick.get('target') or {}
        rec['target_id'] = target.get('id')
        rec['selection'] = pick.get('status')
        if (rec['browser_uuid'] != result.get('browser_uuid') or
                rec['target_id'] != result.get('target_id')):
            rec['status'] = 'IDENTITY_CHANGED'
            return rec
        if call_deadline - time.monotonic() <= 0.3:
            rec['status'] = 'BUDGET_EXHAUSTED'
            rec['stage'] = 'budget_before_ws'
            return rec
        rec['stage'] = 'ws'
        ws = _new_page_socket(result['endpoint'], target, max(0.2, min(3.0, call_deadline - time.monotonic())))
        tr = nav3.Trace(deadline)
        if call_deadline - time.monotonic() <= 0.3:
            rec['status'] = 'BUDGET_EXHAUSTED'
            rec['stage'] = 'budget_before_frame'
            return rec
        rec['stage'] = 'frame'
        tree = tr.call(ws, 'Page.getFrameTree', timeout=max(0.2, min(2.0, call_deadline - time.monotonic())))
        frame = (((tree or {}).get('result') or {}).get('frameTree') or {}).get('frame') or {}
        rec['frame'] = frame.get('id')
        rec['loader_id'] = frame.get('loaderId')
        rec['frame_url'] = frame.get('url')
        expected_loader = ((result.get('navigation_commit') or {}).get('loader_id')
                           or (result.get('main_frame') or {}).get('loader_id'))
        rec['expected_loader'] = expected_loader
        rec['loader_matches_commit'] = (rec['loader_id'] == expected_loader) if expected_loader else None
        if call_deadline - time.monotonic() <= 0.3:
            rec['status'] = 'BUDGET_EXHAUSTED'
            rec['stage'] = 'budget_before_evaluate'
            return rec
        rec['stage'] = 'evaluate'
        rec['dom'] = tr.evaluate(ws, nav3.SNAPSHOT_EXPR, timeout=max(0.2, min(2.0, call_deadline - time.monotonic())))
        ecalls = [c for c in tr.calls if c.get('method') == 'Runtime.evaluate']
        last = ecalls[-1] if ecalls else {}
        ferrs = tr.failures or []
        msg = (str(last.get('error') or '') + ' ' +
               ' '.join(str(f.get('error') or '') for f in ferrs[-4:])).lower()
        if rec['dom'] is not None:
            rec['eval_class'] = 'EVAL_OK'
        elif any(m in msg for m in ('eof', 'closed', '10054', 'reset', 'broken pipe')):
            rec['eval_class'] = 'EVAL_TRANSPORT'
        elif last.get('timeout') or 'timed out' in msg or 'timeout' in msg:
            rec['eval_class'] = 'EVAL_TIMEOUT'
        elif (last.get('reply') or {}).get('error'):
            rec['eval_class'] = 'EVAL_CDP_ERROR'
        elif ((last.get('reply') or {}).get('result') or {}).get('exceptionDetails'):
            rec['eval_class'] = 'EVAL_JS_EXCEPTION'
        else:
            rec['eval_class'] = 'EVAL_NO_VALUE'
        rec['status'] = 'OK' if rec['dom'] is not None else 'NO_DOM'
        rec['finished_utc'] = iso_now()
        rec['finished_monotonic'] = time.monotonic()
        t0m = result.get('t0_monotonic_epoch')
        if t0m:
            rec['issued_offset_s'] = round(issued_m - t0m, 3)
            rec['completed_offset_s'] = round(rec['finished_monotonic'] - t0m, 3)
            rec['end_elapsed_s'] = round(rec['finished_monotonic'] - issued_m, 3)
            rec['budget_ok'] = rec['end_elapsed_s'] <= 8.05
            rec['on_time'] = 90.0 <= rec['issued_offset_s'] <= 91.0
        elif rec.get('deadline_epoch'):
            rec['late_s'] = round(rec['issued_epoch'] - rec['deadline_epoch'], 3)
            rec['on_time'] = 0.0 <= rec['late_s'] <= 1.0
    except Exception as exc:  # noqa: BLE001
        rec['status'] = 'PROBE_UNUSABLE'
        rec['error'] = f'{type(exc).__name__}: {exc}'
    finally:
        if tr is not None:
            rec['calls'] = tr.calls
            rec['failures'] = tr.failures
            rec['errors'] = tr.errors
        rec['finished_utc'] = iso_now()
        rec['finished_monotonic'] = time.monotonic()
        if ws is not None:
            try:
                ws.close()
            except Exception:  # noqa: BLE001
                pass
        try:
            run_dir = Path(result.get('run') or '.')
            with (run_dir / 'end-read-calls.jsonl').open('a', encoding='utf-8') as fh:
                fh.write(json.dumps(rec, ensure_ascii=False) + chr(10))
        except Exception:  # noqa: BLE001
            pass
        lst = result.setdefault('end_check', [])
        if not any(x is rec for x in lst):
            lst.append(rec)
    return rec


def lock_observation(result, block, observed_at, end_rec=None, window_complete=False):
    """Freeze the original verdict and window before any diagnosis.

    R28 lost a whole sparse page result because the guest tail could start
    while the gate was still doing reconnect/trace.  This file is written and
    fsynced to a final name at the end of the original observation, so the
    verdict survives anything that happens afterwards.
    """
    samples = result.get('samples') or []
    start = next((s for s in samples if s.get('live') is not None), None)
    end = next((s for s in reversed(samples) if s.get('live') is not None), None)
    obs = {
        'schema': 'xk-page-observation/1', 'locked_utc': observed_at,
        'mode': result.get('mode'), 'observe_mode': (result.get('observe') or {}).get('mode'),
        'window_s': (result.get('observe') or {}).get('window_s'),
        'outcome': block, 'start_sample': start, 'end_sample': end,
        'end_check': end_rec, 'window_complete': window_complete,
        'reads': len(samples), 'failures': result.get('failures'),
        'calls': result.get('calls'), 'target_id': result.get('target_id'),
        'browser_uuid': result.get('browser_uuid'), 'main_frame': result.get('main_frame'),
    }
    path = Path(result.get('run') or '.') / 'page-observation.json'
    _atomic_json(path, obs)
    result['observation_file'] = str(path)
    return obs


def observe(mode, run, out, expected, title, h1, deadline_s, timeout_s, post_s, ready_s, observe_mode='dense'):
    run = Path(run)
    out = Path(out)
    deadline = time.monotonic() + max(10.0, deadline_s)
    trace = nav3.Trace(deadline)
    result = {
        'schema': 'xk-first-navigation/1', 'generated_at': iso_now(), 'mode': mode,
        'run': str(run), 'expected_url': expected, 'expected_title': title,
        'expected_h1': h1, 'deadline_s': deadline_s,
        'endpoint': None, 'browser_uuid': None, 'target_id': None,
        'target_selection': None, 'http_version': None, 'http_list_first': None,
        'main_frame': None, 'gate_reads': [], 'gate': None, 'navigate': None,
        'navigation_commit': None, 'final_live': None, 'identity_after': None,
        'outcome': 'NOT_STARTED', 'ok': False, 'samples': trace.samples,
        'events': trace.events, 'calls': trace.calls, 'errors': trace.errors,
        'failures': trace.failures, 'timing': {},
    }

    def fail(outcome):
        result['outcome'] = outcome
        return result

    endpoint_file = run / 'cdp-endpoint.txt'
    ready_end = time.monotonic() + ready_s
    version = targets = None
    while time.monotonic() < ready_end and nav3.remaining(deadline) > 0.5:
        try:
            if endpoint_file.is_file() and not result['endpoint']:
                result['endpoint'] = endpoint_file.read_text(encoding='utf-8-sig').strip()
            if result['endpoint']:
                version, targets = read_list(result['endpoint'], min(timeout_s, nav3.remaining(deadline)))
                if version and isinstance(targets, list) and pick_targets(targets, expected)['status'] != 'NO_PAGE':
                    break
        except Exception as exc:  # noqa: BLE001
            result['errors'].append({'stage': 'wait_endpoint', 'error': str(exc)})
        time.sleep(0.5)
    if not result['endpoint'] or not version or not isinstance(targets, list):
        return fail('ENDPOINT_UNAVAILABLE')
    result['http_version'] = version
    result['http_list_first'] = {'observed_at': iso_now(), 'targets': targets}
    result['browser_uuid'] = (version or {}).get('webSocketDebuggerUrl')
    pick = pick_targets(targets, expected)
    result['target_selection'] = pick
    result['target_id'] = (pick.get('target') or {}).get('id')

    if pick['status'] == 'EXPECTED_AMBIGUOUS' or pick['status'] == 'AMBIGUOUS_BLANK':
        return fail('AMBIGUOUS_TARGET')
    if pick['status'] == 'NO_PAGE' or pick['status'] == 'OTHER_PAGE':
        return fail('NO_INITIAL_BLANK_TARGET')

    target = pick['target']
    if not target or not result['browser_uuid']:
        return fail('NO_BROWSER_UUID')
    wsurl = urllib.parse.urlsplit(target.get('webSocketDebuggerUrl') or '')
    if not wsurl.path:
        return fail('NO_TARGET_WEBSOCKET')
    ws_path = wsurl.path + (('?' + wsurl.query) if wsurl.query else '')

    def try_attach():
        w = nav3.probe.WebSocket(result['endpoint'], ws_path, timeout_s)
        tr = nav3.Trace(deadline)
        init = {}
        for method in ('Page.enable', 'Runtime.enable', 'Performance.enable'):
            rep = tr.call(w, method, timeout=timeout_s)
            init[method] = {'ok': bool(rep and not (isinstance(rep, dict) and rep.get('error'))),
                            'seconds': (tr.calls[-1].get('seconds') if tr.calls else None)}
        tree = tr.call(w, 'Page.getFrameTree', timeout=timeout_s)
        frame = (((tree or {}).get('result') or {}).get('frameTree') or {}).get('frame') or {}
        return w, tr, init, frame

    attach_log = []
    page_ws = None
    trace = None
    main = {}
    for attempt in (1, 2):
        w, tr, init, frame = try_attach()
        main = frame
        attach_log.append({'attempt': attempt, 'init': init, 'frame': frame.get('id'),
                           'loader': frame.get('loaderId')})
        if frame.get('id') and all(v['ok'] for v in init.values()):
            page_ws, trace = w, tr
            break
        try:
            w.close()
        except Exception:  # noqa: BLE001
            pass
        if attempt == 1:
            try:
                ver2, tg2 = read_list(result['endpoint'], min(timeout_s, nav3.remaining(deadline)))
                pick2 = pick_targets(tg2 or [], expected)
                same = ((ver2 or {}).get('webSocketDebuggerUrl') == result['browser_uuid'] and
                        (pick2.get('target') or {}).get('id') == result['target_id'])
                attach_log[-1]['reconnect_identity_same'] = same
                if not same:
                    result['attach'] = attach_log
                    return fail('IDENTITY_CHANGED')
            except Exception as exc:  # noqa: BLE001
                attach_log[-1]['reconnect_error'] = str(exc)
    result['attach'] = attach_log
    if page_ws is None:
        return fail('ATTACH_TIMEOUT')
    result['main_frame'] = {'id': main.get('id'), 'loader_id': main.get('loaderId')}
    result['timing']['attach_utc'] = iso_now()

    try:
        if mode == 'a':
            # A never navigates: observe the index-launched document with the
            # same poll and classifier used for B.
            result['t0_monotonic_epoch'] = time.monotonic()
            result['t0_monotonic_s'] = round(result['t0_monotonic_epoch'], 6)
            result['t0_utc'] = iso_now()
            result['timing']['observe_started_utc'] = result['t0_utc']
            result['observe_deadline_epoch'] = time.time() + post_s
            result['observe_deadline_monotonic'] = time.monotonic() + post_s
            if observe_mode == 'sparse':
                trace.sample(page_ws, 'observe_start', timeout=timeout_s)
                end = time.monotonic() + max(0.0, post_s)
                while time.monotonic() < end and nav3.remaining(deadline) > 0.5:
                    time.sleep(min(2.0, max(0.05, end - time.monotonic())))
                ec = end_check(result, expected, deadline, timeout_s)
                result['end_check_result'] = ec
                if ec.get('dom') is not None:
                    trace.samples.append({'label': 'observe_end_fresh', 'at_s': round(time.monotonic() - trace.started, 3),
                                          'observed_at': iso_now(), 'live': ec['dom']})
                result['window_complete'] = (ec.get('status') == 'OK')
                result['observe'] = {'mode': 'sparse', 'window_s': post_s, 'reads': [r.get('label') for r in trace.samples]}
            else:
                trace.poll(page_ws, post_s, stop_on_content=True, expected_url=expected, timeout=timeout_s)
                while time.monotonic() < result.get('observe_deadline_monotonic', 0.0) and nav3.remaining(deadline) > 1.0:
                    time.sleep(0.2)
                ec = end_check(result, expected, deadline, timeout_s)
                result['end_check_result'] = ec
                if ec.get('dom') is not None:
                    trace.samples.append({'label': 'observe_end_fresh', 'at_s': round(time.monotonic() - trace.started, 3),
                                          'observed_at': iso_now(), 'live': ec['dom']})
                result['window_complete'] = (ec.get('status') == 'OK')
                result['observe'] = {'mode': 'dense', 'window_s': post_s, 'reads': len(trace.samples)}
            valid = last_valid_sample(trace)
            result['last_valid_sample'] = valid
            result['last_read'] = trace.samples[-1] if trace.samples else None
            ecr = result.get('end_check_result') or {}
            final = ecr.get('dom') if ecr.get('dom') is not None else (valid.get('live') if valid else None)
            result['final_live'] = final
            block = nav3.classify_live(final, expected, title, h1)
            result['content_observed'] = (block == 'CONTENT_PRESENT')
            result['end_read_on_time'] = bool((ecr or {}).get('on_time'))
            lock_observation(result, block, iso_now(), ecr, bool(result.get('window_complete')))
            if final is None or block != 'CONTENT_PRESENT' or trace.failures:
                diagnostic_reconnect(result, expected, deadline, timeout_s)
            trec, tframes = collect_trace_socket(result['endpoint'], target, deadline, timeout_s)
            result['trace'] = trec
            result['tracing_frames'] = tframes
            result['tracing_error'] = trec.get('error')
            procs, perr = browser_process_list(result['endpoint'], result['browser_uuid'], deadline, timeout_s)
            result['browser_processes'] = procs
            result['browser_probe_error'] = perr
            after = identity_check(result['endpoint'], result['browser_uuid'], result['target_id'],
                                   expected, min(timeout_s, nav3.remaining(deadline)))
            result['identity_after'] = after
            result['outcome'] = block
            result['ok'] = (block == 'CONTENT_PRESENT' and after['status'] == 'SAME')
            return result

        if pick['status'] == 'EXPECTED_PRESENT':
            # The browser was already asked for the index (or navigated by
            # itself): B must not send a second navigation.  Observe only.
            trace.poll(page_ws, post_s, stop_on_content=True, expected_url=expected, timeout=timeout_s)
            result['final_live'] = trace.samples[-1].get('live') if trace.samples else None
            result['outcome'] = 'NATURAL_READY_NO_SEND'
            return result

        # B: two bounded reads, both must be empty about:blank, then re-check.
        result['t0_monotonic_epoch'] = time.monotonic()
        result['t0_monotonic_s'] = round(result['t0_monotonic_epoch'], 6)
        result['t0_utc'] = iso_now()
        result['timing']['observe_started_utc'] = result['t0_utc']
        result['observe_deadline_epoch'] = time.time() + post_s
        result['observe_deadline_monotonic'] = time.monotonic() + post_s
        r1 = trace.sample(page_ws, 'gate_read_1', timeout=timeout_s)
        fails_before = len(trace.failures)
        time.sleep(0.25)
        r2 = trace.sample(page_ws, 'gate_read_2', timeout=timeout_s)
        result['gate_reads'] = [{'label': 'gate_read_1', 'live': r1}, {'label': 'gate_read_2', 'live': r2}]
        ident = identity_check(result['endpoint'], result['browser_uuid'], result['target_id'],
                               expected, min(timeout_s, nav3.remaining(deadline)))
        delta = len(trace.failures) - fails_before
        decision = gate_decision(r1, r2, ident['status'], delta, expected)
        result['gate'] = {**decision, 'identity_row': ident, 'failures_delta': delta}
        if not decision['allow']:
            result['outcome'] = 'GATE_REFUSED'
            return result
        events_before = len(trace.events)
        result['send_intent'] = True
        result['sends'] = 0
        request_id = trace.next_id
        sent = iso_now()
        reply = trace.call(page_ws, 'Page.navigate', {'url': expected}, timeout=timeout_s)
        completed = iso_now()
        result['sends'] = 1
        call = next((c for c in reversed(trace.calls) if c.get('method') == 'Page.navigate'), {})
        reply_result = (reply or {}).get('result') or {}
        result['navigate'] = {
            'url': expected, 'request_id': request_id, 'sent_utc': sent,
            'completed_utc': completed, 'seconds': call.get('seconds'),
            'reply_error': (reply or {}).get('error'), 'timeout': call.get('timeout'),
            'reply_frame_id': reply_result.get('frameId'),
            'reply_loader_id': reply_result.get('loaderId'),
            'events_before': events_before,
        }
        if not reply or (reply or {}).get('error') or call.get('timeout'):
            result['outcome'] = 'NAVIGATE_NO_MATCHING_REPLY'
            return result
        trace.poll(page_ws, post_s, stop_on_content=True, expected_url=expected, timeout=timeout_s)
        # Early content must not move the end read: keep the original 90 s
        # deadline (tolerance checked in end_check).
        while time.monotonic() < result.get('observe_deadline_monotonic', 0.0) and nav3.remaining(deadline) > 1.0:
            time.sleep(0.2)
        commit = nav3.navigation_commit(trace.events, events_before, (main or {}).get('id'),
                                        (main or {}).get('loaderId'), expected)
        result['navigation_commit'] = commit
        ecb = end_check(result, expected, deadline, timeout_s)
        result['end_check_result'] = ecb
        if ecb.get('dom') is not None:
            trace.samples.append({'label': 'observe_end_fresh', 'at_s': round(time.monotonic() - trace.started, 3),
                                  'observed_at': iso_now(), 'live': ecb['dom']})
        result['window_complete'] = (ecb.get('status') == 'OK')
        valid = last_valid_sample(trace)
        result['last_valid_sample'] = valid
        result['last_read'] = trace.samples[-1] if trace.samples else None
        final = ecb.get('dom') if ecb.get('dom') is not None else (valid.get('live') if valid else None)
        result['final_live'] = final
        block = nav3.classify_live(final, expected, title, h1)
        result['content_observed'] = (block == 'CONTENT_PRESENT')
        result['end_read_on_time'] = bool((ecb or {}).get('on_time'))
        lock_observation(result, block, iso_now(), ecb, bool(result.get('window_complete')))
        if final is None or block != 'CONTENT_PRESENT' or trace.failures:
            diagnostic_reconnect(result, expected, deadline, timeout_s)
        trec, tframes = collect_trace_socket(result['endpoint'], target, deadline, timeout_s)
        result['trace'] = trec
        result['tracing_frames'] = tframes
        result['tracing_error'] = trec.get('error')
        procs, perr = browser_process_list(result['endpoint'], result['browser_uuid'], deadline, timeout_s)
        result['browser_processes'] = procs
        result['browser_probe_error'] = perr
        after = identity_check(result['endpoint'], result['browser_uuid'], result['target_id'],
                               expected, min(timeout_s, nav3.remaining(deadline)))
        result['identity_after'] = after
        result['timing']['nav_sent_utc'] = sent
        loader_match = bool(commit.get('found') and reply_result.get('loaderId')
                            and commit.get('loader_id') == reply_result.get('loaderId'))
        result['commit_matches_reply_loader'] = loader_match
        if commit.get('found') and loader_match and block == 'CONTENT_PRESENT' and after['status'] == 'SAME':
            result['outcome'] = 'FIRST_NAV_COMMIT_OK'
            result['ok'] = True
        elif block == 'CONTENT_PRESENT' and not commit.get('found'):
            result['outcome'] = 'CONTENT_WITHOUT_MATCHING_COMMIT'
        elif commit.get('found') and not loader_match:
            result['outcome'] = 'COMMIT_LOADER_MISMATCH'
        else:
            result['outcome'] = 'FIRST_NAV_NO_CONTENT'
        return result
    finally:
        try:
            page_ws.close()
        except Exception:  # noqa: BLE001
            pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--mode', choices=['a', 'b'], required=True)
    ap.add_argument('--run', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--expected-url', default=INDEX)
    ap.add_argument('--expected-title', default='初赛指定测试页 · x-kernel + Chromium')
    ap.add_argument('--expected-h1', default='“中国电子杯”赛题测试页 · 静态渲染验收')
    ap.add_argument('--deadline', type=float, default=90.0)
    ap.add_argument('--timeout', type=float, default=8.0)
    ap.add_argument('--observe', choices=['dense', 'sparse'], default='dense')
    ap.add_argument('--post-sec', type=float, default=50.0)
    ap.add_argument('--ready-sec', type=float, default=60.0)
    args = ap.parse_args()
    try:
        result = observe(args.mode, args.run, args.out, args.expected_url, args.expected_title,
                         args.expected_h1, args.deadline, args.timeout, args.post_sec, args.ready_sec,
                         args.observe)
    except Exception as exc:  # noqa: BLE001 - persist the full failure before exiting
        import traceback
        failure = {'schema': 'xk-gate-failure/1', 'generated_at': iso_now(), 'stage': 'observe',
                   'error_type': type(exc).__name__, 'error': str(exc),
                   'traceback': traceback.format_exc(), 'out': args.out}
        fp = Path(args.out).with_name('page-check-failed.json')
        fp.parent.mkdir(parents=True, exist_ok=True)
        fp.write_text(json.dumps(failure, ensure_ascii=False, indent=2) + chr(10), encoding='utf-8')
        raise
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes((json.dumps(result, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
    print(json.dumps({'mode': args.mode, 'outcome': result.get('outcome'), 'ok': result.get('ok'),
                      'navigate': (result.get('navigate') or {}).get('request_id'),
                      'commit': (result.get('navigation_commit') or {}).get('found')}, ensure_ascii=False))
    return 0 if result.get('ok') else 1


if __name__ == '__main__':
    raise SystemExit(main())
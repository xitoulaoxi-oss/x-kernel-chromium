"""Compare browser and page CDP routes in a live session, with an expected-URL
target match and a total deadline.  Derived from tests/cdp_route_diagnostic.py;
the original is kept."""
from pathlib import Path
import argparse, importlib.util, json, http.client, time, urllib.parse

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('probe', ROOT / 'host/page_probe.py')
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)

INDEX = 'file:///usr/share/kiosk/official/index.html'
DEADLINE_S = 90.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', required=True)
    args = ap.parse_args()
    run = Path(args.run)
    deadline = time.monotonic() + DEADLINE_S
    rows = []

    def past():
        return time.monotonic() > deadline

    def get(endpoint, path):
        u = urllib.parse.urlsplit(endpoint)
        c = http.client.HTTPConnection(u.hostname, u.port, timeout=8)
        try:
            c.request('GET', path, headers={'Connection': 'close'})
            return json.loads(c.getresponse().read())
        finally:
            c.close()

    def call(ws, ident, method, params=None, session=None):
        if past():
            rows.append({'method': method, 'skipped': 'total deadline'})
            return None
        message = {'id': ident, 'method': method, 'params': params or {}}
        if session:
            message['sessionId'] = session
        start = time.monotonic()
        ws.send(json.dumps(message).encode())
        try:
            while True:
                reply = ws.receive()
                if reply.get('method'):
                    rows.append({'event': reply})
                if reply.get('id') == ident:
                    rows.append({'method': method, 'session': session, 'reply': reply,
                                 'seconds': round(time.monotonic() - start, 3)})
                    return reply
                if past():
                    rows.append({'method': method, 'timeout': 'total deadline'})
                    return None
        except Exception as exc:
            rows.append({'method': method, 'session': session, 'error': str(exc),
                         'seconds': round(time.monotonic() - start, 3)})
            return None

    try:
        endpoint = (run / 'cdp-endpoint.txt').read_text().strip()
        expected = INDEX
        p = run / 'page-check.targets.json'
        if p.is_file():
            try:
                expected = json.loads(p.read_text(encoding='utf-8-sig')).get('expected_url') or INDEX
            except Exception:
                pass
        version = get(endpoint, '/json/version')
        targets = get(endpoint, '/json/list')
        pages = [t for t in targets if t.get('type') == 'page']
        target = next((t for t in pages if t.get('url') == expected), pages[0] if pages else None)
        rows.append({'endpoint': endpoint, 'expected_url': expected,
                     'page_targets': [{'id': t.get('id'), 'url': t.get('url'), 'title': t.get('title')} for t in pages],
                     'selected': {'id': target.get('id'), 'url': target.get('url'), 'title': target.get('title')} if target else None})
        if target is None:
            rows.append({'error': 'no page target'})
        else:
            ws = probe.WebSocket(endpoint, urllib.parse.urlsplit(version['webSocketDebuggerUrl']).path, 8)
            try:
                call(ws, 1, 'Browser.getVersion')
                call(ws, 2, 'Target.getTargets')
                attached = call(ws, 3, 'Target.attachToTarget', {'targetId': target['id'], 'flatten': True})
                session = attached.get('result', {}).get('sessionId') if attached else None
                if session:
                    call(ws, 4, 'Runtime.evaluate', {'expression': '1+1', 'returnByValue': True}, session)
            finally:
                ws.close()
            ws = probe.WebSocket(endpoint, urllib.parse.urlsplit(target['webSocketDebuggerUrl']).path, 8)
            try:
                call(ws, 5, 'Runtime.evaluate', {'expression': '1+1', 'returnByValue': True})
                call(ws, 6, 'Runtime.evaluate', {'expression': 'document.readyState', 'returnByValue': True})
                call(ws, 7, 'Runtime.evaluate', {'expression': 'document.title', 'returnByValue': True})
                call(ws, 8, 'Runtime.evaluate', {'expression': 'location.href', 'returnByValue': True})
                call(ws, 9, 'Runtime.evaluate', {'expression': 'document.documentElement ? document.documentElement.innerHTML.length : -1', 'returnByValue': True})
                call(ws, 10, 'Runtime.evaluate', {'expression': 'document.body ? document.body.innerHTML.length : -1', 'returnByValue': True})
                call(ws, 11, 'Runtime.evaluate', {'expression': 'document.contentType', 'returnByValue': True})
            finally:
                ws.close()
    except Exception as exc:
        rows.append({'error': str(exc)})
    out = run / ('cdp-routes-v2-' + str(time.time_ns()) + '.json')
    out.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(rows, ensure_ascii=True))


if __name__ == '__main__':
    main()

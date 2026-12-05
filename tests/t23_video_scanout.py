"""Measure a local T23 video and key echoes at the QEMU virtual framebuffer."""
from __future__ import annotations

from contextlib import closing
import math
from pathlib import Path
import socket
import struct
import time

from PIL import Image

from input_experience import Browser, Input, Qmp, http_json, write_json


VIDEO_URL = 'file:///tmp/xk-video-response/probe.html'
COLORS = ((241, 13, 238), (5, 231, 161))
TRIALS = 16
PERIOD = 1.25
CUTOFF = 1.2
POLL_INTERVAL = .025
MARKER_OFFSETS = ((0, 0), (-8, -8), (-8, 8), (8, -8), (8, 8))


def add_video_trial(source, assets, replace_once):
    for name in ('probe.html', 'motion.webm'):
        if not (assets / name).is_file():
            raise ValueError(f'Missing video asset: {assets / name}')
    source = replace_once(source, 'for src, name in files:',
                          f'files.extend((pathlib.Path({str(assets)!r}) / n, n) '
                          'for n in ("probe.html", "motion.webm"))\nfor src, name in files:')
    source = replace_once(source, '"-monitor", "none", "-display", "none", "-no-reboot", "-snapshot",',
                          '"-monitor", "none", "-display", "none", "-no-reboot", "-snapshot",\n'
                          '    "-vnc", f"unix:{REPO / \'video.sock\'}",')
    source = replace_once(source, '{CDP_HOST_PORT}-:9222', '{CDP_HOST_PORT}-:9223')
    hook = f'''    if finished and frame_result.get("file"):
        sys.path.insert(0, {str(Path(__file__).resolve().parent)!r})
        from t23_video_scanout import collect
        video_dir = "/tmp/xk-video-response"
''' + r'''        bootstrap = (
            f"mkdir -p {video_dir} && "
            f"wget -q -O {video_dir}/probe.html http://10.0.2.2:{HTTP_PORT}/probe.html && "
            f"wget -q -O {video_dir}/motion.webm http://10.0.2.2:{HTTP_PORT}/motion.webm && "
            "printf '#!/bin/sh\\nexec nc -w 15 127.0.0.1 9222\\n' > /tmp/xk-video-cdp.sh && "
            "chmod +x /tmp/xk-video-cdp.sh && "
            "(setsid nc -lk -p 9223 -e /tmp/xk-video-cdp.sh </dev/null >/tmp/xk-video-cdp.log 2>&1 &) && "
            "sleep 1 && wget -T 3 -q -O /tmp/xk-video-targets http://127.0.0.1:9223/json/list; "
            "echo XK_VIDEO_BOOTSTRAP=$?\n"
        )
        sock.sendall(bootstrap.encode())
        if not pump(90, r"(?m)^XK_VIDEO_BOOTSTRAP=[0-9]+\r?$"):
            (OUT / "video-error.txt").write_text("Missing guest bootstrap result", encoding="utf-8")
        collect(CDP_HOST_PORT, QMP_PORT, REPO / "video.sock", OUT / "video.json")
'''
    source = replace_once(source, 'finally:\n    stop_evt.set()', hook + 'finally:\n    stop_evt.set()')
    compile(source, 'T23 Linux video diagnostic runner', 'exec')
    return source


class Scanout:
    """Read raw RFB pixels from the test VM's private Unix socket (RFC 6143)."""

    def __init__(self, sock):
        self.sock = sock
        version = b'RFB 003.008\n'
        if self.read(12) != version:
            raise ValueError('Expected RFB 3.8 from the local QEMU')
        self.sock.sendall(version)
        if 1 not in self.read(self.read(1)[0]):
            raise ValueError('The private framebuffer requires unexpected authentication')
        self.sock.sendall(b'\x01')
        if self.read(4) != b'\0' * 4:
            raise ValueError('The private framebuffer rejected the session')
        self.sock.sendall(b'\x01')
        self.width, self.height, size = struct.unpack('!HH16xI', self.read(24))
        self.read(size)
        self.sock.sendall(struct.pack('!B3xBBBBHHHBBB3x', 0, 32, 24, 0, 1, 255, 255, 255, 16, 8, 0))
        self.sock.sendall(struct.pack('!BxHi', 2, 1, 0))

    def read(self, length):
        data = bytearray()
        while len(data) < length:
            chunk = self.sock.recv(length - len(data))
            if not chunk:
                raise EOFError('QEMU closed the local framebuffer')
            data.extend(chunk)
        return bytes(data)

    def region(self, left, top, width, height):
        if not (0 <= left < left + width <= self.width and 0 <= top < top + height <= self.height):
            raise ValueError('Scanout request outside the framebuffer')
        self.sock.sendall(struct.pack('!BBHHHH', 3, 0, left, top, width, height))
        if self.read(1) != b'\0':
            raise ValueError('Expected a raw framebuffer update')
        count, = struct.unpack('!xH', self.read(3))
        image = Image.new('RGB', (width, height))
        for _ in range(count):
            x, y, w, h, encoding = struct.unpack('!HHHHi', self.read(12))
            if encoding != 0 or x + w > self.width or y + h > self.height:
                raise ValueError('Unexpected framebuffer rectangle')
            block = Image.frombytes('RGB', (w, h), self.read(w * h * 4), 'raw', 'BGRX')
            image.paste(block, (x - left, y - top))
        return image

    def locate(self, state):
        image = self.region(0, 0, self.width, min(240, self.height))
        pixels = image.load()
        color = COLORS[state]
        for y in range(8, image.height - 8, 4):
            for x in range(8, image.width - 8, 4):
                if all(pixels[x + dx, y + dy] == color for dx, dy in MARKER_OFFSETS):
                    return x, y
        raise ValueError('Response marker is absent from the top of the virtual display')


def evaluate(browser, expression, await_promise=False):
    result = browser.call('Runtime.evaluate', expression=expression,
                          returnByValue=True, awaitPromise=await_promise)
    if 'exceptionDetails' in result:
        raise RuntimeError(f'Video page evaluation failed for {expression}')
    return result['result'].get('value')


def echo(scanout, point, keyboard, initial):
    left, top = point
    sync_started = time.perf_counter()
    while scanout.region(left, top, 1, 1).getpixel((0, 0)) != COLORS[initial]:
        if time.perf_counter() >= sync_started + CUTOFF:
            raise ValueError('Scanout marker is out of sync before the next key')
        time.sleep(POLL_INTERVAL)
    sent = time.perf_counter()
    keyboard.key('spc')
    acknowledged = time.perf_counter()
    last = sent
    bounds = None
    while time.perf_counter() < sent + CUTOFF:
        requested = time.perf_counter()
        pixel = scanout.region(left, top, 1, 1).getpixel((0, 0))
        received = time.perf_counter()
        if pixel == COLORS[1 - initial]:
            if received <= sent + CUTOFF:
                bounds = [round((t - sent) * 1000, 3) for t in (last, received)]
            break
        last = requested
        time.sleep(max(0, POLL_INTERVAL - (received - requested)))
    return {'echo_ms_bounds': bounds, 'qmp_ack_ms': round((acknowledged - sent) * 1000, 3),
            'sync_ms': round((sent - sync_started) * 1000, 3)}


def collect(cdp_port, qmp_port, frame_socket, output):
    endpoint = f'http://127.0.0.1:{cdp_port}'
    deadline = time.monotonic() + 20
    while True:
        try:
            targets, _ = http_json(endpoint, '/json/list', 4)
            break
        except (OSError, RuntimeError, ValueError):
            if time.monotonic() >= deadline:
                raise
            time.sleep(.5)
    target, = [item for item in targets if item['type'] == 'page' and
               item['url'] == 'file:///usr/share/kiosk/official/index.html']
    browser = Browser(endpoint, target)
    with closing(browser.ws), socket.socket(socket.AF_UNIX) as frames:
        frames.settimeout(3)
        frames.connect(str(frame_socket))
        scanout = Scanout(frames)
        window = browser.call('Browser.getWindowForTarget', targetId=target['id'])
        browser.call('Browser.setWindowBounds', windowId=window['windowId'], bounds={'windowState': 'fullscreen'})
        browser.call('Page.navigate', url=VIDEO_URL)
        browser.call('Page.bringToFront')
        deadline = time.monotonic() + 50
        while evaluate(browser, 'window.videoProbe?.ready()') is not True:
            if time.monotonic() >= deadline:
                raise TimeoutError('Local video did not become ready')
            time.sleep(.5)
        initial = evaluate(browser, 'Number(document.querySelector("#marker").dataset.state)')
        point = scanout.locate(initial)
        duration = evaluate(browser, 'document.querySelector("video").duration')
        if duration <= TRIALS * PERIOD:
            raise ValueError(f'Clip too short for the key schedule: {duration}s')
        report = dict(geometry=[scanout.width, scanout.height], marker=point, cutoff_ms=CUTOFF * 1000,
                      key_period_ms=PERIOD * 1000, poll_interval_ms=POLL_INTERVAL * 1000,
                      clip_duration_s=duration, phases=[])
        write_json(output, report)
        qmp = Qmp(qmp_port)
        try:
            keyboard = Input(qmp)
            for _ in range(2):
                evaluate(browser, 'window.videoProbe.setPhase(true,"large")', True)
                start = evaluate(browser, 'window.videoProbe.start()')
                if start['source'] != [1280, 720] or start['displayWidth'] != 1120 or not start['visible']:
                    raise ValueError(f'Unexpected video geometry or focus: {start}')
                phase = dict(start=start, trials=[])
                report['phases'].append(phase)
                for index in range(TRIALS):
                    trial_start = time.perf_counter()
                    trial = echo(scanout, point, keyboard, (start['marker'] + index) % 2)
                    phase['trials'].append(trial)
                    write_json(output, report)
                    if index % 3 == 2:
                        evaluate(browser, '1')
                    time.sleep(max(0, trial_start + PERIOD - time.perf_counter()))
                stop = evaluate(browser, 'window.videoProbe.stop()')
                phase['stop'] = stop
                if (not stop['visible'] or stop['paused'] or len(stop['events']) != TRIALS
                        or stop['frames'] <= start['frames']):
                    raise ValueError(f'Incomplete playback or guest key delivery: {stop}')
                phase['frames'] = stop['frames'] - start['frames']
                phase['dropped'] = stop['dropped'] - start['dropped']
                write_json(output, report)
        finally:
            qmp.file.close()
            qmp.close()
    attempts = [row for phase in report['phases'] for row in phase['trials']]
    observed = sorted(row['echo_ms_bounds'][1] for row in attempts if row['echo_ms_bounds'])
    frames = sum(phase['frames'] for phase in report['phases'])
    dropped = sum(phase['dropped'] for phase in report['phases'])
    rank = math.ceil(.95 * len(attempts))
    report['result'] = dict(attempts=len(attempts), within_cutoff=len(observed), frames=frames, dropped=dropped,
                            drop_percent=round(dropped * 100 / frames, 3),
                            scanout_p95_upper_ms=observed[rank - 1] if len(observed) >= rank else None)
    write_json(output, report)

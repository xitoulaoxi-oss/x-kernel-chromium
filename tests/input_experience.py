"""Measure real QMP keyboard and mouse input on a dedicated Chromium page."""
from __future__ import annotations

import argparse
from collections import deque
import hashlib
import json
import math
import os
from pathlib import Path
import re
import select
import socket
import statistics
import subprocess
import sys
import time
import urllib.parse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "host"))
from page_probe import WebSocket, http_json
from qmp_memory_export import Qmp

URL = "file:///tmp/input-experience.html"
POSITIONS = [(24, 36), (250, 140)]


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def qemu_processes():
    processes = subprocess.check_output(["tasklist", "/NH"], text=True, errors="replace")
    return [line for line in processes.splitlines() if line.lower().startswith("qemu-system-")]


class Browser:
    def __init__(self, endpoint, target):
        url = urllib.parse.urlsplit(target["webSocketDebuggerUrl"])
        self.endpoint = endpoint
        self.ws = WebSocket(endpoint, url.path, 8, buffered=False)
        self.seq = 0
        self.pending = deque()
        try:
            self.call("Runtime.enable")
            self.call("Runtime.addBinding", name="reportInput")
        except Exception:
            self.ws.close()
            raise

    def _receive(self):
        message = self.ws.receive()
        arrived = time.perf_counter()
        if message.get("method") == "Runtime.bindingCalled":
            params = message["params"]
            if params["name"] == "reportInput":
                self.pending.append((arrived, json.loads(params["payload"])))
        return message

    def call(self, method, **params):
        self.seq += 1
        self.ws.send(json.dumps({"id": self.seq, "method": method, "params": params}).encode())
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            msg = self._receive()
            if msg.get("id") != self.seq:
                continue
            if "error" in msg:
                raise RuntimeError(f"{method}: {msg['error']}")
            return msg["result"]
        raise TimeoutError(f"No response to {method}")

    def layout(self):
        response = self.call("Runtime.evaluate", expression="window.inputProbe?.layout()", returnByValue=True)
        if "exceptionDetails" in response:
            raise RuntimeError("Cannot read input probe layout")
        return response["result"].get("value")

    def clock_interval(self):
        before = time.perf_counter() * 1000
        layout = self.layout()
        after = time.perf_counter() * 1000
        guest = layout.get("clock_ms") if layout else None
        return (before - guest, after - guest) if guest is not None else None

    def window(self, target_id, x, y):
        try:
            result = self.call("Browser.getWindowForTarget", targetId=target_id)
            bounds = dict(left=x, top=y, width=900, height=620)
            self.call("Browser.setWindowBounds", windowId=result["windowId"], bounds=bounds)
        except RuntimeError as exc:
            return str(exc)
        time.sleep(0.35)
        return None

    def harvest(self, kind):
        processed = []
        while self.pending:
            arrived, record = self.pending.popleft()
            if record["type"] == kind:
                processed.append((arrived, record))
        return processed

    def wait_for_echo(self, value, deadline):
        # The unbuffered WebSocket lets select account for all unread bytes.
        # Wait for the binding event before sending another renderer query.
        sock = self.ws.conn.sock
        while True:
            for observed, record in self.harvest("echo"):
                if record["value"] == value:
                    return observed, record
            remaining = deadline - time.perf_counter()
            if remaining <= 0 or not select.select([sock], [], [], remaining)[0]:
                return None
            timeout = sock.gettimeout()
            try:
                sock.settimeout(max(0.001, deadline - time.perf_counter()))
                self._receive()
            finally:
                sock.settimeout(timeout)


class FirstKeyTrace:
    """Record a bounded CDP trace on a socket separate from the input observer."""
    def __init__(self, path):
        self.path = path
        self.ws = None
        self.started = False
        self.complete = False
        self.events = 0
        self.error = None

    def exchange(self, ident, method, seconds, **params):
        deadline = time.monotonic() + seconds
        self.ws.send(json.dumps({"id": ident, "method": method, "params": params}).encode())
        replied = False
        with self.path.open("a", encoding="utf-8") as raw:
            while (remaining := deadline - time.monotonic()) > 0:
                self.ws.conn.sock.settimeout(remaining)
                message = self.ws.receive()
                if message.get("id") == ident:
                    if "error" in message:
                        raise RuntimeError(f"{method}: {message['error']}")
                    replied = True
                if message.get("method") == "Tracing.dataCollected":
                    for event in message["params"]["value"]:
                        raw.write(json.dumps(event) + "\n")
                        self.events += 1
                if message.get("method") == "Tracing.tracingComplete":
                    self.complete = True
                    if message.get("params", {}).get("dataLossOccurred"):
                        raise RuntimeError("Chromium reports lost trace data")
                if replied and (method == "Tracing.start" or self.complete):
                    return
        raise TimeoutError(f"{method} did not complete")

    def start(self, browser):
        try:
            result = browser.call("Runtime.evaluate", expression="window.inputProbe.traceFirstKey()",
                                  returnByValue=True)
            if result.get("result", {}).get("value") is not True:
                raise RuntimeError("Cannot enable first-key trace marks")
            version, _ = http_json(browser.endpoint, "/json/version", 5)
            path = urllib.parse.urlsplit(version.get("webSocketDebuggerUrl", "")).path
            if not path:
                raise RuntimeError("Browser DevTools socket was unavailable")
            self.ws = WebSocket(browser.endpoint, path, 8)
            self.exchange(1, "Tracing.start", 8, transferMode="ReportEvents",
                          categories="devtools.timeline,toplevel,input,blink.user_timing")
            self.started = True
        except (EOFError, OSError, RuntimeError, ValueError) as exc:
            self.error = f"{type(exc).__name__}: {exc}"

    def finish(self):
        try:
            if self.started:
                self.exchange(2, "Tracing.end", 25)
        except (EOFError, OSError, RuntimeError, ValueError) as exc:
            self.error = f"{type(exc).__name__}: {exc}"
        finally:
            if self.ws:
                try:
                    self.ws.close()
                except OSError as exc:
                    self.error = self.error or f"Trace socket close: {exc}"


class Input:
    def __init__(self, qmp, evdev_log=None, wheel_protocol="separate"):
        self.qmp = qmp
        self.evdev_log = evdev_log
        self.wheel_protocol = wheel_protocol

    def events(self, events):
        if events:
            self.qmp.cmd({"execute": "input-send-event", "arguments": {"events": events}})

    def key(self, key):
        self.qmp.cmd({"execute": "send-key", "arguments": {
            "keys": [{"type": "qcode", "data": key}], "hold-time": 40}})

    def button(self, name, down):
        self.events([{"type": "btn", "data": {"button": name, "down": down}}])

    def wheel(self, direction):
        button = "wheel-" + direction
        if self.wheel_protocol == "paired":
            self.events([{"type": "btn", "data": {"button": button, "down": down}}
                         for down in (True, False)])
        else:
            self.button(button, True)
            time.sleep(0.05)
            self.button(button, False)

    def evdev_wheel(self):
        if self.evdev_log is None:
            return None
        text = self.evdev_log.read_text(encoding="utf-8", errors="replace")
        return re.findall(r"INPUT_WHEEL_EVDEV code=(\d+) value=(-?\d+) time=([\d.]+)", text)

    def move(self, dx, dy):
        self.events([{"type": "rel", "data": {"axis": axis, "value": value}}
                     for axis, value in (("x", dx), ("y", dy)) if value])

    def walk(self, dx, dy):
        while dx or dy:
            step_x, step_y = max(-4, min(4, dx)), max(-4, min(4, dy))
            self.move(step_x, step_y)
            dx -= step_x
            dy -= step_y
            time.sleep(0.012)

    def point(self, x, y):
        self.move(-4000, -4000)
        time.sleep(0.15)
        self.walk(x, y)
        time.sleep(0.12)

    def click(self, x, y, previous=None):
        if previous is None:
            self.point(x, y)
        else:
            self.walk(x - previous["x"], y - previous["y"])
            time.sleep(0.12)
        try:
            self.button("left", True)
            time.sleep(0.09)
        finally:
            self.button("left", False)


def target_at(layout, name):
    r = layout["rects"][name]
    x, y = layout["origin"]
    return round(x + r["left"] + r["width"] / 2), round(y + r["top"] + r["height"] / 2)


def receive(browser, kind, pause=0.25):
    time.sleep(pause)
    layout = browser.layout()
    matches = browser.harvest(kind)
    return matches, layout


def echo_stages(record, key, sent, observed, before, after):
    down = record.get("keydown")
    if not down or down["key"] != key or not 0 < down["at"] <= down["handled"]:
        return {}
    details = {"dom_keydown_queue_ms": down["handled"] - down["at"],
               "dom_keydown_to_input_ms": record["input_handled_ms"] - down["handled"]}
    if before is None or after is None:
        return details
    low, high = max(before[0], after[0]), min(before[1], after[1])
    first = down["at"] - sent * 1000
    last = observed * 1000 - record["raf_clock_ms"]
    # A guest timestamp from a CDP evaluation lies between sending its
    # request and receiving its reply. Keep only offsets consistent with both
    # clocks and causal ordering of this input and observed echo.
    low, high = max(low, -first), min(high, last)
    if low <= high:
        details["host_to_guest_keydown_ms_range"] = [first + low, first + high]
        details["guest_raf_to_host_ms_range"] = [last - high, last - low]
    return details


def sample_echo(browser, inputs, expected, key, **fields):
    before = browser.clock_interval()
    browser.harvest("echo")
    sent = time.perf_counter()
    inputs.key(key)
    ack = time.perf_counter()
    reply = browser.wait_for_echo(expected, ack + 1.0)
    result = {}
    if reply:
        observed, record = reply
        after = browser.clock_interval()
        result = {"dom_raf_ms": record["event_to_raf_ms"],
                  "host_to_echo_observed_ms": (observed - sent) * 1000,
                  **echo_stages(record, key, sent, observed, before, after)}
    return {"kind": "key", "key": key, "expected": expected, "ok": reply is not None,
            "qmp_round_trip_ms": (ack - sent) * 1000, **result, **fields}


def measure_position(browser, inputs, target_id, position, emit, wheel_only=False, key_only=False,
                     first_key_field=None):
    x, y = position
    placement_error = browser.window(target_id, x, y)
    layout = browser.layout()
    if not layout or layout["dpr"] != 1:
        raise RuntimeError("Input probe requires the instrumented page at devicePixelRatio=1")
    if layout["window"] != list(position):
        raise RuntimeError(f"Window position mismatch: {layout['window']} vs {position}: {placement_error}")
    wx, wy = layout["window"]
    inputs.point(max(24, wx + 120), max(75, wy + 200))
    layout = browser.layout()
    if not layout["origin"]:
        raise RuntimeError("No trusted pointer event available for viewport origin")
    fields = {"requested_window": list(position), "observed_window": layout["window"]}
    emit({"kind": "layout", "placement_error": placement_error, "layout": layout, **fields})
    if wheel_only:
        measure_wheel(browser, inputs, layout, emit, fields, "no_scroll_reset")
        modes = ("pointer_reenter", "pointer_stays")
        if position == POSITIONS[1]:
            modes = tuple(reversed(modes))
        for mode in modes:
            measure_wheel(browser, inputs, layout, emit, fields, mode)
        return

    if first_key_field is not None:
        expression = (
            "(() => {"
            "const field = document.querySelector('#text');"
            f"field.type = {json.dumps(first_key_field)};"
            "return field.type;"
            "})()"
        )
        response = browser.call("Runtime.evaluate", expression=expression, returnByValue=True)
        if response.get("result", {}).get("value") != first_key_field:
            raise RuntimeError("First-key input type was not applied")
        fields["first_key_field"] = first_key_field

    inputs.click(*target_at(layout, "text"))
    _, focus = receive(browser, "click")
    if focus["focused"] != "text":
        if first_key_field is not None:
            raise RuntimeError("First-key diagnostic requires trusted pointer focus")
        emit({"kind": "setup", "ok": False, "reason": "text box did not receive pointer focus", **fields})
    expected = focus["value"]
    for key in "asdfjklm":
        expected += key
        emit(sample_echo(browser, inputs, expected, key, **fields))
        time.sleep(0.10)
    if key_only:
        return

    # Both methods use the same requested targets. A missing observation
    # forces homing on the next tracked click and is recorded as such.
    modes = ("home_each_click", "track_last_click")
    if position == POSITIONS[1]:
        modes = tuple(reversed(modes))
    for mode in modes:
        previous = None
        for name in ("left", "center", "right") * 3:
            expected_point = target_at(layout, name)
            browser.harvest("click")
            relative = previous if mode == "track_last_click" else None
            started = time.perf_counter()
            inputs.click(*expected_point, previous=relative)
            action_ms = (time.perf_counter() - started) * 1000
            records, _ = receive(browser, "click")
            clicks = [record for _, record in records]
            last = clicks[-1] if clicks else None
            previous = last if len(clicks) == 1 else None
            emit({"kind": "click", "mode": mode, "relative": relative is not None,
                  "target": name, "intended": expected_point, "events": clicks, "action_ms": action_ms,
                  "error_px": math.hypot(last["x"] - expected_point[0], last["y"] - expected_point[1]) if last else None,
                  "ok": len(clicks) == 1 and last["target"] == name, **fields})

    handle = target_at(layout, "handle")
    drop = target_at(layout, "drop")
    for _ in range(3):
        inputs.point(*handle)
        browser.layout()
        browser.harvest("drag")
        try:
            inputs.button("left", True)
            time.sleep(0.12)
            inputs.walk(drop[0] - handle[0], drop[1] - handle[1])
            time.sleep(0.12)
        finally:
            inputs.button("left", False)
        records, _ = receive(browser, "drag")
        drags = [record for _, record in records]
        emit({"kind": "drag", "intended_start": handle, "intended_end": drop, "events": drags,
              "ok": len(drags) == 1 and drags[0]["target"] == "drop" and drags[0]["moves"] >= 2, **fields})

    measure_wheel(browser, inputs, layout, emit, fields, "pointer_reenter")


def measure_wheel(browser, inputs, layout, emit, fields, mode):
    center = target_at(layout, "center")
    inputs.point(*center)
    # Keep both directions away from the scroll boundaries during testing.
    if mode != "no_scroll_reset":
        browser.call("Runtime.evaluate", expression="scrollTo(0, 600)")
    if mode == "pointer_reenter":
        inputs.point(*center)
    before = browser.layout()
    if mode != "no_scroll_reset" and before["scroll_y"] != 600:
        raise RuntimeError("Could not establish wheel probe's initial scroll position")
    directions = ("down", "down", "up", "up")
    if mode == "no_scroll_reset":
        directions = ("down",) * 3
    elif fields["requested_window"] == list(POSITIONS[1]) and mode == "pointer_reenter":
        directions = tuple(reversed(directions))
    for pulse, direction in enumerate(directions, 1):
        before = browser.layout()["scroll_y"]
        browser.harvest("wheel")
        raw_before = inputs.evdev_wheel()
        error = None
        try:
            inputs.wheel(direction)
        except RuntimeError as exc:
            error = str(exc)
        records, after = receive(browser, "wheel", 0.8)
        wheel = [record for _, record in records]
        sign = 1 if direction == "down" else -1
        delta = after["scroll_y"] - before
        raw_after = inputs.evdev_wheel()
        emit({"kind": "wheel", "mode": mode, "pulse": pulse,
              "direction": direction, "events": wheel, "qmp_error": error,
              "evdev": raw_after[len(raw_before):] if raw_before is not None else None,
              "scroll_before": before, "scroll_after": after["scroll_y"], "scroll_delta": delta,
              "ok": error is None and sign * delta > 0
              and any(sign * event["dy"] > 0 for event in wheel), **fields})


def wait_for_browser(proc, out):
    endpoint_file = out / "cdp-endpoint.txt"
    deadline = time.monotonic() + 125
    last_error = None
    while time.monotonic() < deadline and proc.poll() is None:
        # Do not poll the guest CDP relay while the boot harness is still
        # issuing serial commands. Refused connects can interleave kernel
        # warnings with the shell's completion frames.
        log_path = out / "console.log"
        browser_started = log_path.is_file() and b"\nINPUT_PROBE_BROWSER_STARTED" in log_path.read_bytes()
        if browser_started and not (out / "04-after-launch-input-experience.png").is_file() and not (
                out / "04-after-launch-input-wheel-compat.png").is_file():
            time.sleep(1)
            continue
        if endpoint_file.is_file() and browser_started:
            endpoint = endpoint_file.read_text(encoding="utf-8").strip()
            try:
                pages, _ = http_json(endpoint, "/json/list", 2)
                targets = [target for target in pages if target.get("url") == URL and target.get("type") == "page"]
                if len(targets) == 1:
                    browser = Browser(endpoint, targets[0])
                    if browser.layout():
                        return browser, targets[0]["id"]
                    browser.ws.close()
            except (EOFError, OSError, RuntimeError, ValueError) as exc:
                last_error = str(exc)
        time.sleep(1)
    raise RuntimeError(f"Probe page did not become observable: {last_error or 'no matching CDP target'}")


def summarize_trials(group):
    result = {"attempted": len(group), "passed": sum(row["ok"] for row in group)}
    for field in ("host_to_echo_observed_ms", "dom_raf_ms",
                  "dom_keydown_queue_ms", "dom_keydown_to_input_ms", "error_px", "action_ms"):
        values = sorted(row[field] for row in group if row.get(field) is not None)
        if values:
            result[field] = {"min": values[0], "median": statistics.median(values),
                             "p95": values[math.ceil(len(values) * 0.95) - 1], "max": values[-1]}
    return result


def summary(rows):
    return {kind: summarize_trials([row for row in rows if row["kind"] == kind])
            for kind in ("key", "click", "wheel", "drag")}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    package = ROOT / "submission/local-finals-t22"
    ap.add_argument("--disk", type=Path, default=package / "disk.img")
    ap.add_argument("--kernel", type=Path, default=package / "kernel/xk-pss-slice-12.bin")
    ap.add_argument("--out", required=True, type=Path)
    modes = ap.add_mutually_exclusive_group()
    modes.add_argument("--wheel-only", action="store_true", help="compare wheel behavior after pointer re-entry and while stationary")
    modes.add_argument("--key-only", action="store_true", help="measure the first eight keys at the first window position")
    ap.add_argument("--key-trace", action="store_true", help="capture a timeline around the first key")
    ap.add_argument("--first-key-field", choices=("text", "password"),
                    help="compare input types with the same trusted first key")
    ap.add_argument("--wheel-reader", type=Path, help="AArch64 evdev reader built from tests/input-wheel-evdev.c")
    ap.add_argument("--wheel-protocol", choices=("separate", "paired"), default="separate")
    ap.add_argument("--wheel-compat", action="store_true",
                    help="test Chromium's legacy X11 wheel path")
    args = ap.parse_args()
    if args.key_trace and not args.key_only:
        ap.error("--key-trace requires --key-only")
    if args.first_key_field and not args.key_trace:
        ap.error("--first-key-field requires --key-trace")
    out = args.out.resolve()
    if qemu_processes():
        raise SystemExit("An existing QEMU instance is active")
    out.mkdir(parents=True, exist_ok=False)
    env = {k: v for k, v in os.environ.items() if k.lower() not in {"http_proxy", "https_proxy", "all_proxy", "no_proxy"}}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    rows = []
    status = "STARTUP_OR_OBSERVATION_INCOMPLETE"
    error = None
    phase = "launch"
    browser = None
    qmp = None
    proc = None
    trace = FirstKeyTrace(out / "key-trace.jsonl") if args.key_trace else None
    with (out / "harness.log").open("wb") as log, (out / "trials.jsonl").open("x", encoding="utf-8") as ledger:
        def emit(row):
            rows.append(row)
            ledger.write(json.dumps(row) + "\n")
            ledger.flush()

        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            input_qmp_port = listener.getsockname()[1]
        command = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                   str(ROOT / "tests/input-experience-session.ps1"), "-Out", str(out),
                   "-Disk", str(args.disk.resolve()), "-Kernel", str(args.kernel.resolve()),
                   "-InputQmpPort", str(input_qmp_port)]
        if args.wheel_reader:
            command.extend(("-WheelReader", str(args.wheel_reader.resolve())))
        if args.wheel_compat:
            command.append("-WheelCompat")
        try:
            proc = subprocess.Popen(command, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
            phase = "wait_for_browser"
            browser, target_id = wait_for_browser(proc, out)
            console = (out / "console.log").read_bytes()
            page_hash = hashlib.sha256((ROOT / "tests/input-experience.html").read_bytes()).hexdigest().encode()
            if b"INPUT_PROBE_PAGE " + page_hash not in console:
                raise RuntimeError("Guest probe page hash was not confirmed")
            if args.wheel_reader and b"INPUT_WHEEL_EVDEV_READY /dev/input/" not in console:
                raise RuntimeError("Guest evdev wheel reader did not start")
            if args.wheel_compat and b"INPUT_PROBE_WHEEL_COMPAT --disable-high-precision-scrolling" not in console:
                raise RuntimeError("Chromium wheel compatibility flag was not staged")
            status = "INPUT_MEASUREMENT_INCOMPLETE"
            phase = "connect_input_qmp"
            qmp = Qmp(input_qmp_port)
            inputs = Input(qmp, out / "console.log" if args.wheel_reader else None, args.wheel_protocol)
            if trace:
                trace.start(browser)
            for position in POSITIONS[:1] if args.key_only else POSITIONS:
                phase = f"input_at_window_{position}"
                measure_position(browser, inputs, target_id, position, emit, wheel_only=args.wheel_only,
                                 key_only=args.key_only, first_key_field=args.first_key_field)
            status = "MEASURED"
        except (EOFError, OSError, RuntimeError, ValueError) as exc:
            error = str(exc)
        finally:
            if trace:
                trace.finish()
            if browser:
                browser.ws.close()
            if qmp:
                qmp.close()
            (out / "stop").touch()
            if proc:
                try:
                    proc.wait(timeout=90)
                except subprocess.TimeoutExpired:
                    error = "Harness did not stop promptly; see harness.log"
                    status = "CLEANUP_INCOMPLETE"
    qemu_after = qemu_processes()
    if qemu_after:
        status, error = "CLEANUP_INCOMPLETE", "A QEMU process remains after the harness exited"
    report = {"status": status, "phase": phase, "error": error, "harness_rc": proc.returncode if proc else None,
              "qemu_after_count": len(qemu_after),
              "wheel_protocol": args.wheel_protocol,
              "wheel_compat": args.wheel_compat,
              "measurement": ("QMP send start to the CDP binding event includes transport; "
                              "DOM input to rAF is guest-side"),
              "click_motion": "<=4-pixel increments and 12 ms pauses; home each click vs start from last observed click",
              "click_by_mode": {mode: summarize_trials([row for row in rows if row.get("mode") == mode])
                                for mode in ("home_each_click", "track_last_click")},
              "metrics": summary(rows)}
    if trace:
        report["key_trace"] = {"started": trace.started, "complete": trace.complete and trace.error is None,
                               "event_count": trace.events, "error": trace.error}
    write_json(out / "input-report.json", report)
    print(json.dumps(report, indent=2))
    return 0 if status == "MEASURED" and proc.returncode == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())

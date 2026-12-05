"""Verify the diagnostic UI and its live guest workload over local QMP/CDP."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import socket
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from input_experience import Browser, Input, Qmp, http_json, qemu_processes, write_json

URL = "http://127.0.0.1:8092/"
DOM = """(() => {
  const data = JSON.parse(document.querySelector('#evidence').textContent);
  const value = id => document.getElementById(id).textContent;
  return {url: location.href, release: value('release-count'), wakes: value('wakes'),
          live: value('live-status'), log: value('live-log'),
          result: document.querySelector('#live-status').dataset.result,
          gpu_visible: !document.querySelector('#gpu').hidden,
          metrics: [...document.querySelectorAll('#metrics tr')].map(row => row.innerText),
          gpu_attempts: data.gpu.screen?.rows.length,
          capability_attempts: data.gpu.capability?.rows.length,
          gate: data.gpu.capability?.gate, webgl: value('webgl')};
})()"""


def evaluate(browser, expression, *, await_promise=False):
    result = browser.call("Runtime.evaluate", expression=expression, returnByValue=True,
                          awaitPromise=await_promise)
    if "exceptionDetails" in result:
        raise RuntimeError(f"Guest evaluation failed: {result['exceptionDetails']}")
    return result["result"].get("value")


def open_guest(proc, out):
    endpoint_file = out / "cdp-endpoint.txt"
    stage_screen = out / "04-after-launch-diagnostics.png"
    deadline = time.monotonic() + 140
    last_error = None
    while time.monotonic() < deadline and proc.poll() is None:
        if endpoint_file.is_file() and stage_screen.is_file():
            endpoint = endpoint_file.read_text(encoding="utf-8").strip()
            try:
                targets, _ = http_json(endpoint, "/json/list", 2)
                match = [target for target in targets if target["type"] == "page" and target["url"] == URL]
                if len(match) == 1:
                    browser = Browser(endpoint, match[0])
                    try:
                        state = evaluate(browser, DOM)
                        if state and state["release"] and state["wakes"]:
                            return browser, state
                    except (OSError, RuntimeError, ValueError, KeyError, EOFError):
                        browser.ws.close()
                        raise
                    browser.ws.close()
            except (OSError, RuntimeError, ValueError, KeyError, EOFError) as exc:
                last_error = str(exc)
        time.sleep(1)
    raise RuntimeError(f"Demo page did not open in guest Chromium: {last_error or 'target not available'}")


def activate(browser, inputs, element):
    active = evaluate(browser, f"document.getElementById({json.dumps(element)}).focus();document.activeElement.id")
    if active != element:
        raise RuntimeError(f"Cannot focus {element} in guest Chromium")
    inputs.key("ret")


def frame(qmp, out, name):
    path = out / name
    qmp.cmd({"execute": "screendump", "arguments": {"filename": str(path), "format": "png"}})
    if path.read_bytes()[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"QMP did not produce PNG evidence: {path}")
    return name


def wait_for_paint(browser):
    evaluate(browser, "new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve(true))))",
             await_promise=True)
    time.sleep(0.6)


def verify(proc, out, port):
    browser, initial = open_guest(proc, out)
    try:
        browser.call("Page.bringToFront")
        qmp = Qmp(port)
        try:
            return verify_page(browser, qmp, out, initial)
        finally:
            qmp.file.close()
            qmp.close()
    finally:
        browser.ws.close()


def verify_page(browser, qmp, out, initial):
    inputs = Input(qmp)
    rejected = evaluate(browser, """fetch('/cgi-bin/socket-probe', {
      method: 'POST', body: 'unauthorized'
    }).then(response => response.status)""", await_promise=True)
    if rejected != 403:
        raise ValueError(f"Invalid guest probe request returned {rejected}; expected 403")
    activate(browser, inputs, "show-release")
    activate(browser, inputs, "run-probe")
    deadline = time.monotonic() + 25
    while time.monotonic() < deadline:
        live = evaluate(browser, DOM)
        if live.get("result") in ("pass", "fail"):
            break
        time.sleep(0.3)
    else:
        raise TimeoutError("The live guest Unix socket check did not finish")
    if live["result"] != "pass":
        raise RuntimeError(f"{live['live']}\n{live['log']}")
    wait_for_paint(browser)
    pictures = [frame(qmp, out, "demo-epoll-live.png")]
    activate(browser, inputs, "show-gpu")
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        gpu = evaluate(browser, DOM)
        if gpu["gpu_visible"]:
            break
        time.sleep(0.3)
    else:
        raise TimeoutError("Guest keyboard did not open the GPU panel")
    checks = {
        "correct_origin": initial["url"] == URL,
        "release_ledger_recomputed": initial["release"] == "29/36 → 36/36",
        "kernel_regression_replayed": initial["wakes"] == "0 → 1",
        "gpu_ledgers_loaded": (gpu["gpu_attempts"], gpu["capability_attempts"], len(gpu["metrics"])) == (12, 4, 4),
        "probe_requires_matching_token": rejected == 403,
        "live_unix_socket_contract": "PASS edge=0 loops=100" in live["log"]
        and "PASS edge=1 loops=100" in live["log"] and "XK_SOCKET_EXIT=0" in live["log"],
    }
    wait_for_paint(browser)
    pictures.append(frame(qmp, out, "demo-gpu.png"))
    evaluate(browser, "document.querySelector('#gpu-results').scrollIntoView({block: 'end'});true")
    wait_for_paint(browser)
    pictures.append(frame(qmp, out, "demo-gpu-results.png"))
    return {"checks": checks, "live": live, "gpu": gpu, "frames": pictures}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    out = parser.parse_args().out.resolve()
    if out.exists() or qemu_processes():
        raise SystemExit("Use a new output directory and stop other QEMU sessions")
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    host_log = out.with_name(out.name + "-host.log")
    command = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
               str(HERE / "run-demo.ps1"), "-Out", str(out), "-Headless", "-VerifyQmpPort", str(port)]
    report = {}
    with host_log.open("wb") as log:
        proc = subprocess.Popen(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
        try:
            report = verify(proc, out, port)
        except (OSError, RuntimeError, ValueError, KeyError, EOFError) as exc:
            report["error"] = f"{type(exc).__name__}: {exc}"
        finally:
            if out.is_dir():
                (out / "stop").touch()
            report["harness_rc"] = proc.wait(timeout=90)
    report["remaining_qemu"] = qemu_processes()
    report["verified"] = ("error" not in report and all(report["checks"].values())
                          and report["harness_rc"] == 0 and not report["remaining_qemu"])
    write_json(out / "verification.json", report)
    print(json.dumps(report, ensure_ascii=True))
    raise SystemExit(0 if report["verified"] else 1)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Same-condition interaction-start diagnostic with host-side freeze trigger.

Only the diagnostic kernel differs from the failed functional/input session.
The trigger watches the guest console for I1/I2 progress and freezes via QMP
before xkwin's 400 s command timeout.
"""
from __future__ import annotations
import argparse, json, pathlib, re, subprocess, sys, time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from host.qmp_memory_export import Qmp  # noqa: E402


def read_text(p: pathlib.Path) -> str:
    try:
        return p.read_text(encoding='utf-8', errors='replace')
    except OSError:
        return ''


def qmp_port(session: pathlib.Path) -> int:
    cmd = read_text(session / 'qemu-cmd.txt')
    return int(re.search(r'-qmp\s+tcp:127\.0\.0\.1:(\d+)', cmd).group(1))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--outdir', required=True)
    ap.add_argument('--kernel', default='artifacts/kernel-conv-trace.bin')
    ap.add_argument('--stall-after', type=int, default=40)
    ap.add_argument('--boot-timeout', type=int, default=150)
    ap.add_argument('--hard-timeout', type=int, default=260)
    args = ap.parse_args()
    d = pathlib.Path(args.outdir)
    d.mkdir(parents=True, exist_ok=True)
    keys = ('check=page;ctrl+end@3;click=230,531@2;type=hello x-kernel@3;check=input;'
            'click=228,691@8;expect-url=file:///usr/share/kiosk/official/layout.html;'
            'ctrl+end@3;cmd=sh /tmp/xk-process-identity.sh')
    scripts = ('guest\\06-fetch-pages.sh;guest\\x1-input.sh;guest\\x2-xorg.sh;'
               'guest\\y3-jwm-stock.sh;guest\\x7-interaction.sh')
    cmd = ['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', 'host\\xkwin.ps1',
           '-Tag', 'ACC15', '-Disk', 'D:\\x-kernel-dsh-bridge\\delivered\\agentos-disk.img',
           '-Kernel', args.kernel, '-ServeManifest', 'guest\\serve-pages.txt', '-Script', scripts,
           '-Upload', 'guest\\process-identity.sh', '-Key', keys,
           '-StartupReadyLauncher', '/tmp/xk-x7-interaction.sh',
           '-StartupReadyColors', '300', '-StartupReadyMax', '3',
           '-StartupReadyWaitSec', '20', '-StartupReadyPollSec', '5',
           '-EnableGuestCdp', '-PageProbeMode', 'page',
           '-ExpectedPageUrl', 'file:///usr/share/kiosk/official/layout.html',
           '-CommandTimeoutSec', '400', '-BootTimeoutSec', '420', '-AfterScriptWait', '10',
           '-Keep', '-OutDir', str(d)]
    out = open(d / 'driver.out.log', 'wb'); err = open(d / 'driver.err.log', 'wb')
    p = subprocess.Popen(cmd, cwd=ROOT, stdout=out, stderr=err)
    timeline = [{'event': 'start-xkwin', 'mono': time.monotonic()}]
    console = d / 'console.log'
    started = False
    last_progress = 0.0
    last_len = -1
    seen_i2 = 0
    trigger = None
    deadline = time.time() + args.hard_timeout
    while time.time() < deadline:
        text = read_text(console)
        if len(text) != last_len:
            last_len = len(text)
            if 'I1 started' in text:
                if not started:
                    started = True
                    last_progress = time.monotonic()
                    timeline.append({'event': 'I1', 'mono': last_progress})
            for m in re.finditer(r'I2 t=(\d+)', text):
                if seen_i2 == 0 or m.start() >= seen_i2:
                    seen_i2 = m.end()
                    last_progress = time.monotonic()
                    timeline.append({'event': 'I2', 't': int(m.group(1)), 'mono': last_progress})
            if 'I4' in text or 'FAILURE_DIAGNOSTICS_BEGIN' in text:
                timeline.append({'event': 'command-complete-marker', 'mono': time.monotonic()})
                break
        if started and last_progress and time.monotonic() - last_progress > args.stall_after:
            trigger = {'event': 'freeze-trigger', 'mono': time.monotonic(),
                       'idle_s': round(time.monotonic() - last_progress, 3),
                       'reason': 'no I2 for threshold'}
            timeline.append(trigger)
            break
        if p.poll() is not None:
            timeline.append({'event': 'xkwin-exited', 'mono': time.monotonic(), 'rc': p.returncode})
            break
        time.sleep(0.5)
    if trigger is None and time.time() >= deadline:
        timeline.append({'event': 'hard-timeout', 'mono': time.monotonic()})
    # Freeze: stop the xkwin host client first (QMP is single-client), then stop
    # the guest and preserve it.  Never auto-resume.
    if p.poll() is None:
        p.terminate()
        try:
            p.wait(timeout=8)
        except subprocess.TimeoutExpired:
            p.kill()
    time.sleep(1)
    result = {'schema': 'xk-stall-trigger/1', 'outdir': str(d), 'timeline': timeline,
              'started_I1': started, 'triggered': trigger is not None,
              'xkwin_rc': p.returncode, 'status': 'NO_TRIGGER'}
    if trigger is not None:
        q = Qmp(qmp_port(d))
        try:
            result['status_before_stop'] = q.cmd({'execute': 'query-status'})
            q.cmd({'execute': 'stop'})
            result['status_after_stop'] = q.cmd({'execute': 'query-status'})
            result['cpus'] = q.cmd({'execute': 'query-cpus-fast'})
            try:
                result['registers'] = q.hmp('info registers')
            except Exception as exc:  # noqa: BLE001
                result['registers_error'] = str(exc)
        finally:
            q.close()
        cap = d / 'ring.json'; raw = d / 'ring.bin'
        rc = subprocess.run([sys.executable, str(ROOT / 'host/ring_capture.py'),
                             '--session', str(d), '--symbol', '0xffff80000092eec0',
                             '--phys-base', '0x40200000', '--out', str(cap),
                             '--raw', str(raw)], cwd=ROOT).returncode
        result['ring_capture_rc'] = rc
        result['status'] = 'FROZEN'
    (d / 'trigger.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result, indent=2))
    return 0 if result['status'] == 'FROZEN' else (1 if result['status'] == 'NO_TRIGGER' else 2)


if __name__ == '__main__':
    raise SystemExit(main())

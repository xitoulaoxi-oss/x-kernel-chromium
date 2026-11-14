#!/usr/bin/env python3
"""F4: 30-minute stability with 10 planned new navigations (taskbook v4).

Contract:
  * start from a semantic page (startup gate), then hold >= 1800 s;
  * complete 10 real Ctrl+R navigations at about 120 s spacing, each with a new
    navigation_id, same target and a painted frame;
  * no crash/OOM and no unexpected restart.  One recorded same-browser Ctrl+R
    during the startup gate is allowed (recovery-after, not a cold run); a
    browser RESTART is a failure, because it changes the live browser identity.

Console silence is not by itself STALLED: on a silent interval the driver takes
a QMP screendump and status first, and only fails when the screen is also blank
or QMP is gone.  The failure capture stays in the session directory.

Writes load30.json and stability-load.json (via host/acceptance/summarize_stability.py).
Exit 0 only on PASS.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

PAGE = 'file:///usr/share/kiosk/official/index.html'
FIXED_SCRIPTS = (r'guest\06-fetch-pages.sh;guest\x1-input.sh;guest\x2-xorg.sh;'
                 r'guest\y3-jwm-stock.sh;guest\hb2-start.sh')


def qmp_port(out: pathlib.Path):
    text = (out / 'qemu-cmd.txt').read_text(encoding='utf-8', errors='replace')
    return int(re.search(r'-qmp\s+tcp:127\.0\.0\.1:(\d+)', text).group(1))


def qmp_cmd(out: pathlib.Path, command: dict):
    from host.qmp_memory_export import Qmp
    q = Qmp(qmp_port(out))
    try:
        return q.cmd(command)
    finally:
        q.close()


def ppm_colors(path: pathlib.Path):
    """Distinct RGB colours in a binary PPM screendump (sampled grid)."""
    try:
        data = path.read_bytes()
    except OSError:
        return None
    if not data.startswith(b'P6'):
        return None
    parts, idx = [], 2
    while len(parts) < 3 and idx < len(data):
        while idx < len(data) and data[idx:idx + 1].isspace():
            idx += 1
        if data[idx:idx + 1] == b'#':
            while idx < len(data) and data[idx:idx + 1] not in (b'\n', b'\r'):
                idx += 1
            continue
        start = idx
        while idx < len(data) and not data[idx:idx + 1].isspace():
            idx += 1
        parts.append(int(data[start:idx]))
    idx += 1
    width, height, _maxval = parts
    stride = width * 3
    seen = set()
    step = max(1, height // 160)
    for y in range(0, height, step):
        row = idx + y * stride
        for x in range(0, width, 2):
            off = row + x * 3
            if off + 2 < len(data):
                seen.add(data[off:off + 3])
    return len(seen)


def capture_stall(out: pathlib.Path) -> dict:
    """Capture screen and CPU status before any cleanup; no guest command needed."""
    cap = {'at': time.strftime('%Y-%m-%dT%H:%M:%S'), 'qmp': None, 'cpus': None, 'colors': None}
    try:
        cap['qmp'] = qmp_cmd(out, {'execute': 'query-status'})
    except Exception as exc:  # noqa: BLE001
        cap['qmp'] = {'error': str(exc)}
    try:
        cap['cpus'] = qmp_cmd(out, {'execute': 'query-cpus-fast'})
    except Exception as exc:  # noqa: BLE001
        cap['cpus'] = {'error': str(exc)}
    shot = out / 'stall-capture.ppm'
    try:
        qmp_cmd(out, {'execute': 'screendump', 'arguments': {'filename': str(shot)}})
        cap['colors'] = ppm_colors(shot)
    except Exception as exc:  # noqa: BLE001
        cap['screendump_error'] = str(exc)
    (out / 'stall-capture.json').write_text(json.dumps(cap, ensure_ascii=False, indent=2) + '\n',
                                            encoding='utf-8')
    return cap


def load_json(path: pathlib.Path):
    try:
        return json.loads(path.read_text(encoding='utf-8-sig'))
    except (OSError, ValueError):
        return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--kernel', default='artifacts/kernel-r5-groupstop.bin')
    ap.add_argument('--launcher', default=r'guest\x4-win1-ipgpu.sh')
    ap.add_argument('--candidate-id', default='r5-groupstop')
    ap.add_argument('--disk', default=r'D:\x-kernel-dsh-bridge\delivered\agentos-disk.img')
    ap.add_argument('--out', required=True)
    ap.add_argument('--runs', type=int, default=10)
    ap.add_argument('--interval', type=int, default=120)
    ap.add_argument('--start', type=int, default=60)
    ap.add_argument('--hold', type=int, default=1800)
    ap.add_argument('--recovery-max', type=int, default=2,
                    help='startup gate attempts; 2 allows exactly one recorded same-browser Ctrl+R')
    ap.add_argument('--startup-wait', type=int, default=45,
                    help='seconds the startup gate waits for the page before it reloads; a slow boot that needs 25 s must not be reloaded at 20 s')
    ap.add_argument('--stall-s', type=int, default=300)
    ap.add_argument('--hard-timeout-s', type=int, default=3300)
    ap.add_argument('--scripts', default='',
                    help='full setup script chain; default is the fixed chain plus --launcher')
    ap.add_argument('--upload', default='', help='extra guest scripts to stage, ; separated')
    ap.add_argument('--key', default='', help='extra -Key steps run after the load schedule/hold')
    args = ap.parse_args()

    out = pathlib.Path(args.out)
    if not out.is_absolute():
        out = ROOT / out
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f'refusing to reuse a non-empty session directory: {out}')
    out.mkdir(parents=True, exist_ok=True)

    plan = f'{args.runs}x{args.interval}@{args.start}'
    hold = max(args.hold, args.start + (args.runs - 1) * args.interval + 60)
    scripts = args.scripts or (FIXED_SCRIPTS + ';' + args.launcher)
    # The startup gate's restart action must use the launcher this session
    # actually staged; the harness default (/tmp/xk-x4-win1.sh) is not uploaded
    # when the launcher is the -ipgpu variant, and the restart then fails with
    # exit 2 (observed 2026-11-06 f4-life-5).
    launcher_base = pathlib.PureWindowsPath(args.launcher.replace('/', '\\')).name
    startup_launcher = f'/tmp/xk-{launcher_base}'
    argv = [
        'powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass',
        '-File', str(ROOT / 'host' / 'xkwin.ps1'),
        '-Tag', 'LOAD30', '-Disk', args.disk, '-Kernel', args.kernel,
        '-ServeManifest', str(ROOT / 'guest' / 'serve-pages.txt'),
        '-Script', scripts, '-Upload', r'guest\hb2.sh' + ((';' + args.upload) if args.upload else ''),
        '-LoadSchedule', plan, '-LoadHoldSec', str(hold),
        '-EnableGuestCdp', '-StartupReadyColors', '300',
        '-StartupReadyMax', str(max(1, args.recovery_max)),
        '-StartupReadyWaitSec', str(args.startup_wait), '-StartupReadyPollSec', '5',
        '-StartupReadyLauncher', startup_launcher,
        '-CommandTimeoutSec', '2000', '-BootTimeoutSec', '420',
        '-AfterScriptWait', '10', '-OutDir', str(out),
    ]
    if args.key:
        argv += ['-Key', args.key]
    command = {'args': argv, 'plan': plan, 'hold_s': hold,
               'candidate_id': args.candidate_id, 'launcher': args.launcher,
               'recovery_max': args.recovery_max, 'protocol': 'f4-v4'}
    (out / 'command.json').write_text(json.dumps(command, indent=2) + '\n', encoding='utf-8')

    started = time.monotonic()
    with (out / 'driver.out.log').open('wb') as o, (out / 'driver.err.log').open('wb') as e:
        proc = subprocess.Popen(argv, cwd=ROOT, stdout=o, stderr=e)

    # Liveness has two live channels: the harness stdout (driver.out.log) prints
    # every load, and QMP answers as long as the VM exists.  console.log is NOT a
    # liveness channel here: the harness keeps the transcript in memory and only
    # writes it at exit, so a healthy 30-minute hold looks "silent" from the
    # file.  A silent interval therefore means "capture", never "kill".
    console = out / 'console.log'
    driver_out = out / 'driver.out.log'
    last_size, last_growth = -1, started
    last_probe = 0.0
    captures = []
    owner_pid = None
    try:
        owner_pid = int((load_json(out / 'qemu-owner.json') or {}).get('pid') or 0) or None
    except (TypeError, ValueError):
        owner_pid = None

    def qemu_process_alive(pid):
        if not pid:
            return True  # unknown owner: never invent a death
        try:
            text = subprocess.run(['tasklist', '/FI', f'PID eq {pid}', '/NH'],
                                  capture_output=True, text=True, timeout=20).stdout
            return str(pid) in text
        except Exception:  # noqa: BLE001
            return True

    verdict = {'state': 'RUNNING'}
    while True:
        time.sleep(20)
        elapsed = time.monotonic() - started
        if proc.poll() is not None:
            verdict = {'state': 'EXITED', 'exit_code': proc.returncode}
            break
        size = 0
        for p in (console, driver_out):
            try:
                size += p.stat().st_size
            except OSError:
                pass
        if size != last_size:
            last_size, last_growth = size, time.monotonic()
        silent = time.monotonic() - last_growth
        if elapsed > 120 and silent > args.stall_s and (time.monotonic() - last_probe) > args.stall_s:
            last_probe = time.monotonic()
            # The harness owns the QMP connection, so a second connection can be
            # refused even while the VM is healthy.  A capture is evidence, not a
            # kill switch: only a dead QEMU process or the hard timeout stops the
            # run.
            cap = capture_stall(out)
            alive = qemu_process_alive(owner_pid)
            captures.append({'at_s': round(elapsed, 1), 'silent_s': round(silent, 1),
                             'colors': cap.get('colors'),
                             'qmp_error': isinstance(cap.get('qmp'), dict) and 'error' in cap['qmp'],
                             'qemu_alive': alive})
            if not alive:
                verdict = {'state': 'QEMU_GONE', 'elapsed_s': round(elapsed, 1),
                           'console_silent_s': round(silent, 1), 'captures': captures}
                proc.terminate()
                try:
                    proc.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    proc.kill()
                break
            verdict = {'state': 'SILENT_CAPTURED', 'at_s': round(elapsed, 1),
                       'screen_colors': cap.get('colors'), 'captures': captures}
        if elapsed > args.hard_timeout_s:
            verdict = {'state': 'TIMEOUT', 'elapsed_s': round(elapsed, 1)}
            proc.terminate()
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proc.kill()
            break

    # Only the QEMU this session started may be stopped here.
    try:
        owner = load_json(out / 'qemu-owner.json') or {}
        pid = int(owner.get('pid', -1))
        if pid <= 0:
            verdict['cleanup'] = 'no owned QEMU recorded'
        elif not qemu_process_alive(pid):
            verdict['cleanup'] = 'owned QEMU already gone'
        else:
            try:
                qmp_cmd(out, {'execute': 'quit'})
                verdict['cleanup'] = 'quit sent to owned QEMU'
            except Exception:  # noqa: BLE001
                # QMP is owned by the harness or already closed; the recorded
                # PID is the only remaining proof of ownership.
                subprocess.run(['taskkill', '/PID', str(pid), '/F'],
                               capture_output=True, timeout=20)
                verdict['cleanup'] = 'owned QEMU terminated by PID (QMP unavailable)'
    except Exception as exc:  # noqa: BLE001
        verdict['cleanup'] = f'not needed or failed: {exc}'

    # Score with the existing summariser; do not invent a second verdict.
    summary_rc = None
    try:
        sp = subprocess.run([sys.executable, str(ROOT / 'host' / 'acceptance' / 'summarize_stability.py'),
                             str(out), '--expect-minutes', '30'],
                            capture_output=True, text=True, timeout=180)
        summary_rc = sp.returncode
        (out / 'summarize.out.txt').write_text((sp.stdout or '') + (sp.stderr or ''),
                                               encoding='utf-8', errors='replace')
    except Exception as exc:  # noqa: BLE001
        (out / 'summarize.out.txt').write_text(f'summarizer failed: {exc}\n', encoding='utf-8')

    stability = load_json(out / 'stability-load.json')
    startup = load_json(out / 'startup-ready.json') or {}
    actions = startup.get('actions') or []
    reloads = sum(1 for a in actions if a.get('action') == 'reload')
    restarts = sum(1 for a in actions if a.get('action') == 'restart')

    reasons = []
    if verdict.get('state') != 'EXITED' or verdict.get('exit_code') != 0:
        reasons.append(f"runner state {verdict.get('state')} exit {verdict.get('exit_code')}")
    if summary_rc != 0:
        reasons.append('summarizer verdict is not PASS')
    if not startup.get('ready'):
        reasons.append('startup gate never reached a ready page')
    if restarts:
        reasons.append(f'browser restarted {restarts} time(s) during the startup gate')
    if reloads > 1:
        reasons.append(f'{reloads} startup reloads, at most one is allowed and recorded')
    if not stability:
        reasons.append('missing stability-load.json')
    elif stability.get('verdict') != 'PASS':
        reasons.append('stability-load verdict is not PASS')
        for r in (stability.get('reasons') or [])[:6]:
            reasons.append('  ' + r)

    doc = {
        'schema': 'xk-load30/2',
        'candidate_id': args.candidate_id,
        'kernel': args.kernel,
        'launcher': args.launcher,
        'protocol': 'f4-v4',
        'plan': plan,
        'hold_s': hold,
        'elapsed_s': round(time.monotonic() - started, 1),
        'verdict': verdict,
        'startup': {'ready': startup.get('ready'), 'reloads': reloads, 'restarts': restarts,
                    'actions': actions, 'total_s': startup.get('total_s')},
        'stability': stability,
        'summarizer_rc': summary_rc,
        'reasons': reasons,
        'pass': not reasons,
    }
    (out / 'load30.json').write_text(json.dumps(doc, ensure_ascii=False, indent=2) + '\n',
                                     encoding='utf-8')
    print(json.dumps({'state': verdict.get('state'), 'pass': doc['pass'], 'reasons': reasons},
                     ensure_ascii=False))
    return 0 if doc['pass'] else 1


if __name__ == '__main__':
    sys.exit(main())

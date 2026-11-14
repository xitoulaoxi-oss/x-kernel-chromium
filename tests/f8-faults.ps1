# F8: three controlled fault sessions (crash / hang / leak) on one candidate.
#
# Each session is a fresh QEMU snapshot and the same five-stage guest chain, so
# every injection starts from a known-good desktop with a live Chromium.  The
# injections are the existing guest scripts; this driver only sequences them and
# leaves the judgement to host/observe.py plus the per-session raw files.
#
#   powershell -NoProfile -ExecutionPolicy Bypass -File tests\f8-faults.ps1
#
# Notes from the first attempt, kept so the next reader does not repeat them:
#   * every path used by a cmd= step must be in -Upload, including y6-evidence.sh;
#   * a semantic page probe after a renderer stop/cont can time out because the
#     DevTools connection does not survive the stop, so the hang session does not
#     use -PageProbeMode (it proves the state transition instead);
#   * the startup stall hits roughly one boot in three, so every session gets the
#     ready gate with a retry budget; these are fault tests, not reliability tests.
param(
    [string]$Disk = 'D:\x-kernel-dsh-bridge\delivered\agentos-disk.img',
    [string]$Kernel = 'artifacts\kernel-qual1.bin',
    [string]$OutRoot = ''
)
$ErrorActionPreference = 'Continue'
$here = Split-Path -Parent $MyInvocation.MyCommand.Definition
$root = [System.IO.Path]::GetFullPath((Join-Path $here '..'))
Set-Location $root
if (-not $OutRoot) {
    $OutRoot = Join-Path $root ('experiments\FINALS-RUNS\F8-' + (Get-Date).ToUniversalTime().ToString('yyyyMMddTHHmmssZ'))
}
New-Item -ItemType Directory -Force $OutRoot | Out-Null
$chain = 'guest\06-fetch-pages.sh;guest\x1-input.sh;guest\x2-xorg.sh;guest\y3-jwm-stock.sh;guest\x4-win1.sh'

function Run-Session([string]$name, [string]$upload, [string]$keys, [switch]$PageProbe) {
    $dir = Join-Path $OutRoot $name
    New-Item -ItemType Directory -Force $dir | Out-Null
    $argv = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', (Join-Path $root 'host\xkwin.ps1'),
        '-Tag', ('F8-' + $name), '-Disk', $Disk, '-Kernel', $Kernel,
        '-ServeManifest', (Join-Path $root 'guest\serve-pages.txt'),
        '-Script', $chain, '-Upload', $upload, '-Key', $keys,
        '-StartupReadyColors', '300', '-StartupReadyMax', '3',
        '-StartupReadyWaitSec', '20', '-StartupReadyPollSec', '5',
        '-CommandTimeoutSec', '300', '-BootTimeoutSec', '420', '-AfterScriptWait', '12',
        '-OutDir', $dir)
    if ($PageProbe) {
        $argv += @('-EnableGuestCdp', '-PageProbeMode', 'page',
            '-ExpectedPageUrl', 'file:///usr/share/kiosk/official/index.html',
            '-WaitTargetSec', '30', '-WaitReadySec', '15')
    }
    & powershell @argv *> (Join-Path $dir 'driver.log')
    $rc = $LASTEXITCODE
    & python (Join-Path $root 'host\observe.py') $dir --warmup-minutes 0 --out (Join-Path $dir 'observe.json') *> (Join-Path $dir 'observe.log')
    $observeRc = $LASTEXITCODE
    return [pscustomobject]@{ session = $name; xkwin_rc = $rc; observe_rc = $observeRc; dir = $dir }
}

$results = @()

# 1) crash: deliver SIGSEGV to the selected child, read its state, then SIGKILL
#    the same pid.  The second signal is not a workaround for a failed test: on
#    this build the first SIGSEGV is observably swallowed (state stays S), so the
#    session records both the delivery and a definite exit.
$results += Run-Session 'crash' 'guest\fault-renderer.sh;guest\fault-status.sh;guest\y6-evidence.sh' `
    'cmd=sh /tmp/xk-fault-renderer.sh crash@6;cmd=sh /tmp/xk-fault-status.sh@2;cmd=sh /tmp/xk-fault-renderer.sh kill@4;cmd=sh /tmp/xk-fault-status.sh@2;cmd=sh /tmp/xk-y6-evidence.sh@2'

# 2) hang: SIGSTOP, read the task state from /proc/<pid>/stat, resume, read again.
#    No page probe: the DevTools connection does not survive the stop and a failed
#    semantic step would abort before the resume.
$results += Run-Session 'hang' 'guest\fault-renderer.sh;guest\fault-status.sh' `
    'cmd=sh /tmp/xk-fault-renderer.sh stop@6;cmd=sh /tmp/xk-fault-status.sh@3;cmd=sh /tmp/xk-fault-renderer.sh cont@5;cmd=sh /tmp/xk-fault-status.sh@3'

# 3) leak: bounded guest-wide growth with Chromium RSS sampled before/during/after.
#    The negative control matters as much as the growth: if Chromium RSS stays flat,
#    the growth must not be attributed to Chromium.
$results += Run-Session 'leak' 'guest\chrome-mem.sh;guest\fault-growth.sh' `
    'cmd=sh /tmp/xk-chrome-mem.sh@4;cmd=sh /tmp/xk-fault-growth.sh 128@6;cmd=sh /tmp/xk-chrome-mem.sh@4;cmd=rm -f /dev/shm/xk-fault-leak && sync && echo FAULT_LEAK_RELEASED@4;cmd=sh /tmp/xk-chrome-mem.sh@4'

$summary = [pscustomobject]@{
    schema = 'xk-f8-faults/1'
    candidate = $Kernel
    generated = (Get-Date).ToString('o')
    sessions = $results
}
$summary | ConvertTo-Json -Depth 5 | Out-File -Encoding utf8 (Join-Path $OutRoot 'f8-summary.json')
$results | Format-Table -AutoSize | Out-String | Write-Output

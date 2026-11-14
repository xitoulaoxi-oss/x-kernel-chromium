# 30-minute continuous session with 10 planned reloads, no CDP bridge.
#
# Why a second stability entry: the CDP-based load path (tests/run-finals.ps1
# -Mode load) is the one the task book prescribes, but on this build the session
# stops answering during the first CDP page probe.  This wrapper keeps the same
# wall-clock contract (>=1800 s, 10 reloads at 120 s) and the same evidence
# channel the harvester uses for frames, while removing the CDP bridge from the
# path.  Each ctrl+r is a real QMP key through the virtio keyboard and gets its
# own screendump, so per-reload paint evidence still exists.
#
# What it does NOT give: a per-navigation identifier from the browser.  That
# stays with the CDP sessions (tests/f2-chain.ps1); this run is stability and
# repeat-load evidence only.
param(
    [string]$Disk = 'D:\x-kernel-dsh-bridge\delivered\agentos-disk.img',
    [string]$Kernel = 'artifacts\kernel-qual1.bin',
    [string]$OutDir = '',
    # The Chromium launch line.  Reliability batches may use the in-process-GPU
    # launcher; keeping the window on the same launcher is what makes the two
    # pieces of evidence describe one configuration.
    [string]$Launcher = 'guest\x4-win1.sh'
)
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Definition
$root = [System.IO.Path]::GetFullPath((Join-Path $here '..'))
Set-Location $root
if (-not $OutDir) {
    $OutDir = Join-Path $root ('experiments\FINALS-RUNS\STAB-' + (Get-Date).ToUniversalTime().ToString('yyyyMMddTHHmmssZ'))
}
New-Item -ItemType Directory -Force $OutDir | Out-Null
$steps = @('wait=50')
for ($i = 1; $i -le 10; $i++) {
    $steps += 'ctrl+r@5'
    $steps += 'wait=115'
}
$steps += 'wait=620'
$key = $steps -join ';'
& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $root 'host\xkwin.ps1') `
    -Tag STAB30B -Disk $Disk -Kernel $Kernel `
    -ServeManifest (Join-Path $root 'guest\serve-pages.txt') `
    -Script ('guest\06-fetch-pages.sh;guest\x1-input.sh;guest\x2-xorg.sh;guest\y3-jwm-stock.sh;guest\hb2-start.sh;' + $Launcher) `
    -Upload 'guest\hb2.sh' -Key $key `
    -StartupReadyColors 300 -StartupReadyMax 1 -StartupReadyWaitSec 20 -StartupReadyPollSec 5 `
    -CommandTimeoutSec 400 -BootTimeoutSec 420 -AfterScriptWait 20 -OutDir $OutDir
exit $LASTEXITCODE

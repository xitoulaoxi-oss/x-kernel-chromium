# F2 single-session functional chain.
#
# The task book forbids stitching the functional verdict from several sessions,
# so this drives ONE guest session through every required item in order:
#   interaction page T1-T6 (js) -> real keyboard echo into the form field (input)
#   -> real mouse click on the link -> layout page C1-C6 (css)
#   -> second window on the static index (A->B), alt+tab twice (B->A)
#   -> layout page C1-C6 again, so the switch is not "the page was never live".
# The final page-probe mode also runs css_layout_probe.py for the geometry
# comparison against the recorded Linux reference.
param(
    [string]$Disk = 'D:\x-kernel-dsh-bridge\delivered\agentos-disk.img',
    [string]$Kernel = 'artifacts\kernel-qual1.bin',
    [string]$OutDir = '',
    # Which guest launcher opens the interaction page.  The reliability batch may
    # use the software-compositing variant; keeping the chain on the same
    # launcher is what makes "same configuration" true.
    [string]$Launcher = 'guest\x7-interaction-gpuoff2.sh',
    [string]$InputText = 'hello x-kernel',
    [switch]$CaptureFailureRoles
)
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Definition
$root = [System.IO.Path]::GetFullPath((Join-Path $here '..'))
Set-Location $root
if (-not $OutDir) {
    $OutDir = Join-Path $root ('experiments\FINALS-RUNS\F2-' + (Get-Date).ToUniversalTime().ToString('yyyyMMddTHHmmssZ'))
}
# A reused session directory lets stale evidence from an earlier run score a
# later one; refuse unless the caller hands over an empty/new directory.
if (Test-Path -LiteralPath $OutDir) {
    if (Get-ChildItem -LiteralPath $OutDir -Force | Select-Object -First 1) {
        throw "refusing to reuse a non-empty session directory: $OutDir"
    }
}
New-Item -ItemType Directory -Force $OutDir | Out-Null
$base = 'file:///usr/share/kiosk/official/'
$typeStep = 'type=' + (ConvertTo-Json -InputObject $InputText -Compress) + '@3'
# The interaction page's self-test only runs after its "run tests" button is
# clicked, and the two coordinate sets belong to different scroll positions:
# the button is at the top of the document, the text field and the link at the
# bottom.  Jump home before the button and end before the field so neither click
# depends on where the previous step left the viewport.
$steps = @(
    ('expect-url=' + $base + 'interaction.html'),
    # A window can exist while its document is still loading.  Check the
    # actual page before sending a click intended to run the JS self-test.
    'check=page',
    'ctrl+home@3',
    'click=164,365@8',
    'check=js',
    'ctrl+end@3',
    'click=230,531@2',
    $typeStep,
    'check=input',
    'click=228,691@10',
    ('expect-url=' + $base + 'layout.html'),
    'check=css',
    'cmd=sh /tmp/xk-f2-tail-gpuoff3.sh@10',
    'cmd=sh /tmp/xk-f2-windows-identity.sh',
    'wait=20',
    ('expect-url=' + $base + 'index.html'),
    'alt+tab@8',
    'cmd=sh /tmp/xk-f2-windows-identity.sh',
    'check=page',
    ('expect-url=' + $base + 'layout.html'),
    'alt+tab@8',
    'check=css',
    'cmd=sh /tmp/xk-f2-windows-identity.sh'
)
$key = $steps -join ';'
$xkArgs = @{
    Tag = 'F2-CHAIN'
    Disk = $Disk
    Kernel = $Kernel
    ServeManifest = Join-Path $root 'guest\serve-pages.txt'
    Script = 'guest\06-fetch-pages.sh;guest\x1-input.sh;guest\x2-xorg.sh;guest\y3-jwm-stock.sh;' + $Launcher
    Upload = 'guest\f2-tail-gpuoff3.sh;guest\f2-windows-identity.sh;guest\xknewwindow'
    Key = $key
    ExpectedInputText = $InputText
    EnableGuestCdp = $true
    PageProbeMode = 'css'
    ExpectedPageUrl = $base + 'layout.html'
    WaitTargetSec = 30
    WaitReadySec = 15
    CollectBrowserProcesses = $true
    AfterRoleSnapshot = '/tmp/xk-f2-windows-identity.sh'
    StartupReadyLauncher = '/tmp/xk-' + (Split-Path -Leaf $Launcher)
    # The first navigation of a fresh browser sometimes never completes (blank
    # window, no renderer).  One real Ctrl+R in the SAME browser recovers it
    # (startup-ready.json records the attempt); the chain must not hide a
    # first-load failure, so the evidence stays in the session directory.
    StartupReadyColors = 300
    StartupReadyMax = 2
    StartupReadyWaitSec = 25
    CommandTimeoutSec = 400
    BootTimeoutSec = 420
    AfterScriptWait = 10
    OutDir = $OutDir
}
if ($CaptureFailureRoles) {
    $xkArgs.Upload += ';guest\startup-process-snapshot.sh'
    $xkArgs.FailureRoleSnapshot = $true
}
# Keep the quoted type= step intact on Windows PowerShell 5.1.
& (Join-Path $root 'host\xkwin.ps1') @xkArgs
$harnessRc = $LASTEXITCODE
# A real session is not scorable until the browser roles are joined to the same
# session's procfs snapshot and the single-session verdict is written.  Doing
# both here keeps "one command, one verdict" true instead of leaving a 13/14
# verdict that only looks incomplete because a post-processing step was manual.
& python (Join-Path $root 'host\process_identity_check.py') $OutDir | Out-Null
$identityRc = $LASTEXITCODE
& python (Join-Path $root 'tests\f2-verdict.py') $OutDir --expected-input $InputText --out (Join-Path $OutDir 'f2-verdict.json')
$verdictRc = $LASTEXITCODE
# Keep the three exit codes apart: an unhealthy harness must not be hidden by a
# green post-processing step, and a red verdict must survive a green harness.
@{ harness = $harnessRc; identity = $identityRc; verdict = $verdictRc } |
    ConvertTo-Json | Set-Content -LiteralPath (Join-Path $OutDir 'f2-exit-codes.json') -Encoding UTF8
if ($harnessRc -ne 0 -or $identityRc -ne 0 -or $verdictRc -ne 0) { exit 1 }
exit 0

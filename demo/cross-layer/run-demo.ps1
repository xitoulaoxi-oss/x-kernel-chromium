param(
    [string]$Out,
    [switch]$Headless,
    [int]$VerifyQmpPort = 0
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location -LiteralPath $root
if (Get-Process -Name 'qemu-system-*' -ErrorAction SilentlyContinue) { throw 'Another QEMU session is active' }
if (-not $Out) { $Out = Join-Path $root ('runs/demo-cross-layer-' + (Get-Date -Format yyyyMMddHHmmss)) }
$Out = [IO.Path]::GetFullPath($Out)
if (Test-Path -LiteralPath $Out) { throw "Output directory must be new: $Out" }
New-Item -ItemType Directory -Path $Out | Out-Null
$page = Join-Path $Out 'xk-diagnostics.html'
$token = Join-Path $Out 'socket-probe.token'
python -B (Join-Path $PSScriptRoot 'build_evidence.py') $page --token-out $token
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
$manifest = Join-Path $Out 'serve-files.txt'
@($page, $token, 'guest/socket-epoll-check', 'demo/cross-layer/guest-http.sh') |
    Set-Content -LiteralPath $manifest -Encoding UTF8
$options = @{
    Tag = 'T23-CROSS-LAYER-DEMO'
    Disk = 'submission/local-finals-t23/disk.img'
    Kernel = 'submission/local-finals-t23/kernel/xk-pss-slice-12.bin'
    Script = 'guest/x1-input.sh;guest/x2-xorg.sh;guest/y3-jwm-stock.sh;demo/cross-layer/launch-diagnostics.sh'
    EnableGuestCdp = $true
    ServeManifest = $manifest
    Vnc = ''
    Display = $(if ($Headless) { 'none' } else { 'gtk' })
    OutDir = $Out
    BootTimeoutSec = 90
    CommandTimeoutSec = 60
    Key = 'wait=600'
    SessionStopFile = Join-Path $Out 'stop'
    AfterScriptWait = 0
}
if ($VerifyQmpPort) { $options.ExtraArg = @('-qmp', "tcp:127.0.0.1:$VerifyQmpPort,server=on,wait=off") }
& (Join-Path $root 'host/xkwin.ps1') @options
exit $LASTEXITCODE

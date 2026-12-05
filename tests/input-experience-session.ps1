param(
    [Parameter(Mandatory)][string]$Out,
    [Parameter(Mandatory)][string]$Disk,
    [Parameter(Mandatory)][string]$Kernel,
    [Parameter(Mandatory)][int]$InputQmpPort,
    [string]$WheelReader,
    [switch]$WheelCompat
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$manifest = Join-Path $Out 'serve-files.txt'
'tests/input-experience.html' | Set-Content -LiteralPath $manifest -Encoding ascii
if ($WheelReader) { Add-Content -LiteralPath $manifest -Value $WheelReader -Encoding ascii }
$config = @{
    Tag = 'INPUT-EXPERIENCE'
    Disk = $Disk
    Kernel = $Kernel
    Script = 'guest/x1-input.sh;guest/x2-xorg.sh;guest/y3-jwm-stock.sh;tests/launch-input-experience.sh'
    ServeManifest = $manifest
    EnableGuestCdp = $true
    ExtraArg = @('-qmp', "tcp:127.0.0.1:$InputQmpPort,server=on,wait=off")
    Key = 'wait=420'
    Vnc = ''
    BootTimeoutSec = 60
    CommandTimeoutSec = 60
    SessionStopFile = Join-Path $Out 'stop'
    AfterScriptWait = 0
    OutDir = $Out
}
if ($WheelCompat) {
    $config.Upload = 'tests/launch-input-experience.sh'
    $config.Script = 'guest/x1-input.sh;guest/x2-xorg.sh;guest/y3-jwm-stock.sh;tests/launch-input-wheel-compat.sh'
}
& (Join-Path $root 'host/xkwin.ps1') @config
exit $LASTEXITCODE

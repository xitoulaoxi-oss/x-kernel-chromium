# Thin wrapper so a caller can pass an ARRAY -ExtraArg through `powershell -File`.
#
# With -File, a [string[]] parameter arrives as one comma-joined string, which is
# why the harness documents -Script/-Key as ';'-joined scalars.  -ExtraArg is a
# QEMU argv fragment and needs real separate elements, so the array is built here
# and splatted inside this process instead.
param(
    [string]$Kernel,
    [string]$Disk,
    [string]$Script,
    [string]$OutDir,
    [string]$Tag,
    [int]$Port2,
    [int]$CommandTimeoutSec = 200
)
$here = Split-Path -Parent $MyInvocation.MyCommand.Definition
$repo = [System.IO.Path]::GetFullPath((Join-Path $here '..'))
$splat = @{
    Tag = $Tag
    Disk = $Disk
    Kernel = $Kernel
    ServeManifest = (Join-Path $repo 'guest\serve-pages.txt')
    Script = $Script
    OutDir = $OutDir
    Keep = $true
    NoShutdown = $true
    CommandTimeoutSec = $CommandTimeoutSec
    BootTimeoutSec = 420
    AfterScriptWait = 8
    ExtraArg = @('-qmp', ('tcp:127.0.0.1:{0},server=on,wait=off' -f $Port2))
}
& (Join-Path $repo 'host\xkwin.ps1') @splat
exit $LASTEXITCODE

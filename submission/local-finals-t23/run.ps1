[CmdletBinding()]
param(
    [switch]$CheckOnly,
    [string]$Out,
    [switch]$Fast2D
)

$verify = Join-Path $PSScriptRoot 'host/verify_t22.py'
if (-not $Out) {
    $parent = Split-Path -Parent $PSScriptRoot
    $repo = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))
    if ((Split-Path -Leaf $parent) -eq 'submission' -and
        (Test-Path -LiteralPath (Join-Path $repo 'OVERVIEW-20261111.md'))) {
        $Out = Join-Path $repo 'runs/t23'
    } else {
        $Out = Join-Path $parent 'runs/t23'
    }
}
$arguments = @('-B', $verify, '--profile', 't23', '--package', $PSScriptRoot, '--out', $Out)
if ($CheckOnly) { $arguments += '--check-only' }
if ($Fast2D) { $arguments += '--fast-2d' }
& python @arguments
exit $LASTEXITCODE

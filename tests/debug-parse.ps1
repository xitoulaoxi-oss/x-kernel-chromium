$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot '..\host\command-result.ps1')
$c = Get-Content -Raw (Join-Path $PSScriptRoot '..\experiments\FINALS-RUNS\20261031T002500Z\iteration\05\A1\console.log')
$d = Get-GuestCommandResultDetail -Transcript $c -Nonce XK8863075 -AtEnd
$d | Format-List

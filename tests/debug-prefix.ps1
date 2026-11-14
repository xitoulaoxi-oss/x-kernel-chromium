$c = Get-Content -Raw (Join-Path $PSScriptRoot '..\experiments\FINALS-RUNS\20261031T002500Z\iteration\05\A1\console.log')
$token = '__XK8863075__rc='
foreach ($line in ($c -split "`n")) {
    $idx = $line.IndexOf($token)
    if ($idx -ge 0) {
        $prefix = $line.Substring(0, $idx)
        Write-Output ('LINE=' + ($line -replace "`r", '<CR>'))
        Write-Output ('PREFIX=' + ($prefix -replace "`r", '<CR>'))
        Write-Output ('MATCH=' + ($prefix -match '(?i)\becho\s*$'))
    }
}

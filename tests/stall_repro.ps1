# Bounded reproduction loop for the "Chromium started, no window" startup failure.
#
# One attempt = one fresh QEMU snapshot, the same five-stage guest chain that a
# cold start uses, then the peer-identity diagnostic script.  The attempt keeps
# its QEMU alive (-no-shutdown) because the failure scene is the evidence: the
# next step reads the epoll registration snapshot and the per-process wait state
# from the still-running guest.
#
# The loop stops at the first attempt whose console never reports a window.
param(
    [string]$Kernel = 'artifacts\kernel-epoll-reg1.bin',
    [string]$Root = 'experiments\FINALS-RUNS\20261103T2225Z\stall-diag',
    [int]$First = 2,
    [int]$Last = 6
)
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Definition
$repo = [System.IO.Path]::GetFullPath((Join-Path $here '..'))
Set-Location $repo
$script = 'guest\06-fetch-pages.sh;guest\x1-input.sh;guest\x2-xorg.sh;guest\y3-jwm-stock.sh;guest\x4-peer-identity-diag.sh'
$rows = @()
for ($i = $First; $i -le $Last; $i++) {
    $name = 'A{0:d2}' -f $i
    $dir = Join-Path $repo (Join-Path $Root $name)
    New-Item -ItemType Directory -Force $dir | Out-Null
    $started = Get-Date
    python host\attempt_runner.py --outdir $dir --kernel $Kernel --script $script --timeout 520 --tag STALLDIAG --no-shutdown | Out-Null
    $console = ''
    if (Test-Path (Join-Path $dir 'console.log')) {
        $console = Get-Content -LiteralPath (Join-Path $dir 'console.log') -Raw
    }
    $window = ($console -match 'wins=[1-9]')
    $attempt = if (Test-Path (Join-Path $dir 'attempt.json')) { Get-Content (Join-Path $dir 'attempt.json') -Raw | ConvertFrom-Json } else { $null }
    $row = [pscustomobject]@{
        attempt = $name; dir = $dir; window = $window
        harness_status = if ($attempt) { $attempt.status } else { 'NO_ATTEMPT' }
        elapsed_s = [math]::Round(((Get-Date) - $started).TotalSeconds, 1)
    }
    $rows += $row
    $rows | ConvertTo-Json -Depth 4 | Out-File -Encoding utf8 (Join-Path $repo (Join-Path $Root 'repro-log.json'))
    Write-Output ("{0} window={1} status={2} {3}s" -f $name, $window, $row.harness_status, $row.elapsed_s)
    if (-not $window) {
        Write-Output "STALL_REPRODUCED $dir"
        break
    }
    # Passing attempt: quit only the QEMU this attempt owns.
    $cmdFile = Join-Path $dir 'qemu-cmd.txt'
    if (Test-Path $cmdFile) {
        $port = [regex]::Match((Get-Content $cmdFile -Raw), '-qmp\s+tcp:127\.0\.0\.1:(\d+)').Groups[1].Value
        if ($port) {
            python -c "import sys; sys.path.insert(0,'.'); from host.qmp_memory_export import Qmp; q=Qmp($port); q.cmd({'execute':'quit'}); q.close()" | Out-Null
        }
    }
    Start-Sleep -Seconds 3
}

# Reproduce the startup stall and capture XK_TRACE_RING from an independent QMP.
#
# Why a second QMP chardev: the harness holds the first one, and when it wedges
# the first endpoint stops answering (observed: connection refused after the
# harness was killed).  With -ExtraArg the session also exposes
#   -qmp tcp:127.0.0.1:<port2>,server=on,wait=off
# so the ring can be read while the harness is still stuck.
#
# Caps: at most (Last-First+1) boots, and the loop stops at the first stall.
param(
    [string]$Kernel = 'artifacts\kernel-epoll-reg2.bin',
    [string]$Root = 'experiments\FINALS-RUNS\ring-trace',
    [int]$First = 1,
    [int]$Last = 4,
    [string]$Disk = 'D:\x-kernel-dsh-bridge\delivered\agentos-disk.img',
    [string]$Symbol = '0xffff80000095eec0'
)
$ErrorActionPreference = 'Continue'
$here = Split-Path -Parent $MyInvocation.MyCommand.Definition
$repo = [System.IO.Path]::GetFullPath((Join-Path $here '..'))
Set-Location $repo
$harness = Join-Path $repo 'host\xkwin.ps1'
$script = 'guest\06-fetch-pages.sh;guest\x1-input.sh;guest\x2-xorg.sh;guest\y3-jwm-stock.sh;guest\x4-peer-identity-diag.sh'
$rows = @()
for ($i = $First; $i -le $Last; $i++) {
    $name = 'T{0:d2}' -f $i
    $dir = Join-Path $repo (Join-Path $Root $name)
    New-Item -ItemType Directory -Force $dir | Out-Null
    $port2 = 63300 + $i
    $started = Get-Date
    # A stalled session can leave the harness wedged for many minutes waiting for
    # the console.  Run it as a process with a wall-clock cap: when the cap
    # expires the harness is stopped, but QEMU (-NoShutdown) and its second QMP
    # endpoint stay alive so the ring can still be read.
    # Start-Process joins -ArgumentList with spaces and does not quote elements,
    # so every path that can contain a space is quoted inside one argument line.
    $argLine = ('-NoProfile -ExecutionPolicy Bypass -File "{0}" -Kernel "{1}" -Disk "{2}" ' +
                '-Script "{3}" -OutDir "{4}" -Tag "{5}" -Port2 {6}') -f `
                (Join-Path $here 'invoke-xkwin-trace.ps1'), $Kernel, $Disk, $script, $dir,
                ('TRACE-{0}' -f $i), $port2
    $child = Start-Process -FilePath 'powershell' -PassThru -NoNewWindow `
        -RedirectStandardOutput (Join-Path $dir 'driver.log') `
        -RedirectStandardError (Join-Path $dir 'driver.err.log') `
        -ArgumentList $argLine
    $finished = $child | Wait-Process -Timeout 330 -ErrorAction SilentlyContinue
    if ($child -and -not $child.HasExited) {
        Stop-Process -Id $child.Id -Force -ErrorAction SilentlyContinue
        Start-Sleep -Seconds 2
    }
    $consolePath = Join-Path $dir 'console.log'
    $console = if (Test-Path $consolePath) { Get-Content -LiteralPath $consolePath -Raw } else { '' }
    $window = ($console -match 'wins=[1-9]')
    $row = [pscustomobject]@{
        attempt = $name; dir = $dir; window = $window; qmp2 = $port2
        elapsed_s = [math]::Round(((Get-Date) - $started).TotalSeconds, 1)
    }
    $rows += $row
    $rows | ConvertTo-Json -Depth 3 | Out-File -Encoding utf8 (Join-Path $repo (Join-Path $Root 'trace-log.json'))
    Write-Output ("{0} window={1} {2}s" -f $name, $window, $row.elapsed_s)
    if ($window) {
        # Owned cleanup: quit only this session's QEMU through its second endpoint.
        python -c "import sys; sys.path.insert(0,'.'); from host.qmp_memory_export import Qmp; q=Qmp($port2); q.cmd({'execute':'quit'}); q.close()" | Out-Null
        Start-Sleep -Seconds 2
        continue
    }
    Write-Output "STALL_CAPTURED $dir"
    & python host\ring_capture.py --session $dir --symbol $Symbol --qmp-port $port2 `
        --out (Join-Path $dir 'ring.json') --raw (Join-Path $dir 'ring.bin') --quit | Out-Null
    & python host\ring_decode.py (Join-Path $dir 'ring.bin') --out (Join-Path $dir 'ring-decoded.json') | Out-Null
    & python tests\ring_stall_summary.py (Join-Path $dir 'ring-decoded.json') | Out-File -Encoding utf8 (Join-Path $dir 'ring-summary.txt')
    & python host\epoll_diag_decode.py --session $dir --table reg --symbol 0xffff800000835080 `
        --qmp-port $port2 --out (Join-Path $dir 'epoll-reg.json') --raw (Join-Path $dir 'epoll-reg.bin') | Out-Null
    Get-Content (Join-Path $dir 'ring-summary.txt') | Select-Object -First 24 | Write-Output
    break
}

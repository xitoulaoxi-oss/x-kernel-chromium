# Post-boot diagnostic sequencing for the navigation entry.
#
# The rule this module enforces is order, not a new protocol:
#   1. the core CDP page probe runs first and its evidence is already on disk;
#   2. only then may optional perf/role/serial steps run;
#   3. optional steps share one short deadline.  A missing, truncated or
#      conflicting completion frame stops the optional phase and is recorded,
#      but it cannot delete or invalidate the core page evidence;
#   4. a core-probe failure is a required-step failure: it is recorded and
#      re-thrown so the harness exits nonzero and the wrapper cleans up.
#
# This file is dot-sourced by host/xkwin.ps1 and by the offline tests.  It does
# not open a console, boot QEMU, or send a guest command itself.

function Get-Utf8Sha256([string]$Text) {
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try {
        $bytes = [System.Text.UTF8Encoding]::new($false).GetBytes($Text)
        return ([BitConverter]::ToString($sha.ComputeHash($bytes)) -replace '-', '').ToLowerInvariant()
    } finally {
        $sha.Dispose()
    }
}

function Get-BoundedTail([string]$Text, [int]$MaxBytes = 4096) {
    if (-not $Text) { return '' }
    $bytes = [System.Text.UTF8Encoding]::new($false).GetBytes($Text)
    if ($bytes.Length -le $MaxBytes) { return $Text }
    $start = $bytes.Length - $MaxBytes
    # Do not split a UTF-8 continuation byte.
    while ($start -lt $bytes.Length -and (($bytes[$start] -band 0xC0) -eq 0x80)) { $start++ }
    return [System.Text.Encoding]::UTF8.GetString($bytes, $start, $bytes.Length - $start)
}

function Write-DiagJson {
    param([string]$Path, $Value, [int]$Depth = 8)
    $json = $Value | ConvertTo-Json -Depth $Depth
    [System.IO.File]::WriteAllText($Path, $json, [System.Text.UTF8Encoding]::new($false))
}

function Invoke-OptionalSerialPhase {
    <# Run optional guest commands after the core probe.

       InvokeCommand is called as `& $InvokeCommand $text $timeout_seconds` and
       must return an object with .status (the command-result frame status),
       .rc and .raw (the transcript tail).  A non-ok frame status stops the
       phase; a real nonzero rc is recorded but the frame itself still counts
       as completed. #>
    param(
        [string[]]$Commands,
        [int]$DeadlineSec = 60,
        [scriptblock]$InvokeCommand,
        [string]$OutDir,
        [string]$CoreProbeCompletedUtc = $null
    )
    if (-not $InvokeCommand) { throw 'InvokeCommand is required' }
    if (-not (Test-Path -LiteralPath $OutDir)) { throw "optional phase output directory missing: $OutDir" }

    $utf8 = [System.Text.UTF8Encoding]::new($false)
    $started = Get-Date
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $rows = New-Object System.Collections.ArrayList
    $status = 'COMPLETE'
    $failure = $null
    $index = 0
    foreach ($cmd in @($Commands)) {
        if (-not $cmd -or -not $cmd.Trim()) { continue }
        if ($sw.Elapsed.TotalSeconds -ge $DeadlineSec) { $status = 'DEADLINE'; break }
        $index++
        $remaining = [int][math]::Max(1, [math]::Floor($DeadlineSec - $sw.Elapsed.TotalSeconds))
        $stepStart = [math]::Round($sw.Elapsed.TotalSeconds, 3)
        $r = $null
        try {
            $r = & $InvokeCommand $cmd $remaining
        } catch {
            $r = [pscustomobject]@{ status = 'exception'; rc = $null; raw = "$_"; detail = "$_" }
        }
        $stepEnd = [math]::Round($sw.Elapsed.TotalSeconds, 3)
        $frameStatus = if ($r -and $r.PSObject.Properties['status']) { [string]$r.status } else { 'exception' }
        $rc = if ($r -and $r.PSObject.Properties['rc']) { $r.rc } else { $null }
        $raw = if ($r -and $r.PSObject.Properties['raw']) { [string]$r.raw } else { '' }
        $class = Get-SerialFailureClass -Status $frameStatus -Rc $rc
        $row = [pscustomobject]@{
            index = $index
            text = $cmd
            started_s = $stepStart
            finished_s = $stepEnd
            timeout_s = $remaining
            frame_status = $frameStatus
            classification = $class
            rc = $rc
            frame_ok = [bool]($frameStatus -eq 'ok')
            raw_bytes = [System.Text.UTF8Encoding]::new($false).GetByteCount($raw)
            raw_sha256 = Get-Utf8Sha256 $raw
        }
        [void]$rows.Add($row)
        if ($frameStatus -ne 'ok') {
            $status = 'FAILED'
            $tail = Get-BoundedTail $raw 4096
            $tailPath = Join-Path $OutDir 'optional-failure-tail.txt'
            [System.IO.File]::WriteAllText($tailPath, $tail, $utf8)
            $failure = [pscustomobject]@{
                index = $index
                text = $cmd
                frame_status = $frameStatus
                classification = $class
                rc = $rc
                raw_bytes = $row.raw_bytes
                raw_sha256 = $row.raw_sha256
                tail_path = $tailPath
                tail_bytes = [System.Text.UTF8Encoding]::new($false).GetByteCount($tail)
                tail_sha256 = Get-Utf8Sha256 $tail
            }
            Write-DiagJson -Path (Join-Path $OutDir 'optional-failure.json') -Value ([pscustomobject]@{
                schema = 'xk-optional-serial-failure/1'
                observed_utc = (Get-Date).ToUniversalTime().ToString('o')
                failure = $failure
                note = 'optional step only; the core page evidence was written before this phase'
            })
            break
        }
    }
    $sw.Stop()
    $doc = [pscustomobject]@{
        schema = 'xk-optional-serial-phase/1'
        started_utc = $started.ToUniversalTime().ToString('o')
        finished_utc = (Get-Date).ToUniversalTime().ToString('o')
        deadline_s = $DeadlineSec
        elapsed_s = [math]::Round($sw.Elapsed.TotalSeconds, 3)
        status = $status
        core_probe_completed_utc = $CoreProbeCompletedUtc
        core_evidence_kept = $true
        commands_total = $index
        commands_completed = @($rows | Where-Object { $_.frame_ok }).Count
        rows = @($rows)
        failure = $failure
    }
    Write-DiagJson -Path (Join-Path $OutDir 'optional-phase.json') -Value $doc
    return [pscustomobject]@{
        status = $status
        elapsed_s = $doc.elapsed_s
        rows = @($rows)
        failure = $failure
        doc_path = (Join-Path $OutDir 'optional-phase.json')
    }
}

function Invoke-PostBootDiagnosticSequence {
    <# Core probe first, then the optional serial phase.

       CoreProbe runs before anything optional.  If it throws, the phase order
       file records CORE_FAILED and the exception is re-thrown.  If it succeeds,
       optional failures are contained: the core files are left untouched and
       the returned object says OPTIONAL_FAILED. #>
    param(
        [scriptblock]$CoreProbe,
        [string[]]$OptionalCommands = @(),
        [scriptblock]$InvokeOptionalCommand,
        [int]$OptionalDeadlineSec = 60,
        [string]$OutDir,
        [string]$EvidenceName = 'diagnostic-phase-order.json'
    )
    if (-not $CoreProbe) { throw 'CoreProbe is required' }
    if (-not (Test-Path -LiteralPath $OutDir)) { throw "diagnostic output directory missing: $OutDir" }

    $coreStarted = Get-Date
    $order = New-Object System.Collections.ArrayList
    [void]$order.Add('core-page-probe')
    try {
        $core = & $CoreProbe
        $coreCompleted = Get-Date
        $coreStatus = 'OK'
    } catch {
        $failed = $_
        $coreCompleted = Get-Date
        Write-DiagJson -Path (Join-Path $OutDir $EvidenceName) -Value ([pscustomobject]@{
            schema = 'xk-diagnostic-phase-order/1'
            probe_first = $true
            boot_count = 1
            status = 'CORE_FAILED'
            order = @($order)
            core_started_utc = $coreStarted.ToUniversalTime().ToString('o')
            core_finished_utc = $coreCompleted.ToUniversalTime().ToString('o')
            core_error = "$failed"
            optional_status = 'NOT_RUN'
        })
        throw
    }

    $pageCheckPath = Join-Path $OutDir 'page-check.json'
    $navResultPath = Join-Path $OutDir 'navigation-result.json'
    $pageCheckMeta = $null
    if (Test-Path -LiteralPath $pageCheckPath) {
        $i = Get-Item -LiteralPath $pageCheckPath
        $pageCheckMeta = [pscustomobject]@{ path = $pageCheckPath; bytes = $i.Length; sha256 = (Get-FileSha256 -Path $pageCheckPath) }
    }
    $navResultMeta = $null
    if (Test-Path -LiteralPath $navResultPath) {
        $i = Get-Item -LiteralPath $navResultPath
        $navResultMeta = [pscustomobject]@{ path = $navResultPath; bytes = $i.Length; sha256 = (Get-FileSha256 -Path $navResultPath) }
    }

    [void]$order.Add('optional-serial')
    $optional = Invoke-OptionalSerialPhase -Commands $OptionalCommands `
        -DeadlineSec $OptionalDeadlineSec -InvokeCommand $InvokeOptionalCommand -OutDir $OutDir `
        -CoreProbeCompletedUtc $coreCompleted.ToUniversalTime().ToString('o')

    $doc = [pscustomobject]@{
        schema = 'xk-diagnostic-phase-order/1'
        probe_first = $true
        boot_count = 1
        status = $(if ($optional.status -eq 'COMPLETE') { 'CORE_AND_OPTIONAL_COMPLETE' } else { 'CORE_OK_OPTIONAL_' + $optional.status })
        order = @($order)
        core_started_utc = $coreStarted.ToUniversalTime().ToString('o')
        core_finished_utc = $coreCompleted.ToUniversalTime().ToString('o')
        core = [pscustomobject]@{
            ok = [bool]($core -and $core.PSObject.Properties['ok'] -and $core.ok)
            page_check = $pageCheckMeta
            navigation_result = $navResultMeta
        }
        optional = [pscustomobject]@{
            status = $optional.status
            elapsed_s = $optional.elapsed_s
            deadline_s = $OptionalDeadlineSec
            commands_completed = @($optional.rows | Where-Object { $_.frame_ok }).Count
            failure = $optional.failure
        }
    }
    Write-DiagJson -Path (Join-Path $OutDir $EvidenceName) -Value $doc
    return [pscustomobject]@{ core = $core; optional = $optional; order = $doc }
}

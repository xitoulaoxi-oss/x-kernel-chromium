# Offline regressions for the v56 serial/probe decoupling.
#
# No QEMU, no guest, no network.  The tests use the real frame parser, the real
# v5 wrapper supervisor (with -OfflineChildCommand), and fake core/optional
# actions to prove the order and the evidence-retention rules.
param(
    [string]$TestOut = '',
    [string]$WrapperPath = '',
    [switch]$KeepChildren
)
$ErrorActionPreference = 'Stop'
$repo = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
Set-Location $repo
. (Join-Path $repo 'host\command-result.ps1')
. (Join-Path $repo 'host\diagnostic-sequence.ps1')
if (-not $WrapperPath) {
    $WrapperPath = Join-Path $repo 'experiments\FINALS-RUNS\20261108T2153Z\continue-v56-serial-decouple\run-nav-v5.ps1'
}
$WrapperPath = [System.IO.Path]::GetFullPath($WrapperPath)
if (-not (Test-Path -LiteralPath $WrapperPath)) { throw "wrapper not found: $WrapperPath" }
if (-not $TestOut) { $TestOut = Join-Path (Split-Path $WrapperPath -Parent) 'selftest' }
New-Item -ItemType Directory -Force -Path $TestOut | Out-Null
. $WrapperPath -LibraryOnly

$results = New-Object System.Collections.ArrayList
function Add-Case {
    param([string]$Name, [bool]$Ok, $Details)
    $row = [pscustomobject]@{ name = $Name; ok = $Ok; details = $Details }
    [void]$results.Add($row)
    Write-Output ("[{0}] {1}" -f $(if ($Ok) { 'PASS' } else { 'FAIL' }), $Name)
    if (-not $Ok) { Write-Output ('       ' + ($Details | ConvertTo-Json -Compress -Depth 6)) }
}
function Write-Json([string]$Path, $Value) {
    [System.IO.File]::WriteAllText($Path, ($Value | ConvertTo-Json -Depth 8), [System.Text.UTF8Encoding]::new($false))
}
function Read-Json([string]$Path) {
    return (Get-Content -LiteralPath $Path -Raw -Encoding UTF8 | ConvertFrom-Json)
}

# 1. Classification names, without changing any frame rule.
$classOk = (
    (Get-SerialFailureClass -Status 'missing' -Rc $null) -eq 'missing_completion_frame' -and
    (Get-SerialFailureClass -Status 'pending' -Rc $null) -eq 'truncated_frame' -and
    (Get-SerialFailureClass -Status 'incomplete' -Rc $null) -eq 'truncated_frame' -and
    (Get-SerialFailureClass -Status 'malformed' -Rc $null) -eq 'malformed_completion_frame' -and
    (Get-SerialFailureClass -Status 'conflict' -Rc $null) -eq 'conflicting_completion_frames' -and
    (Get-SerialFailureClass -Status 'ok' -Rc 0) -eq 'ok' -and
    (Get-SerialFailureClass -Status 'ok' -Rc 127) -eq 'nonzero_exit'
)
Add-Case -Name 'serial_failure_classes_do_not_promote_frames' -Ok $classOk -Details ([pscustomobject]@{
    missing = (Get-SerialFailureClass -Status 'missing' -Rc $null)
    truncated = (Get-SerialFailureClass -Status 'pending' -Rc $null)
    conflict = (Get-SerialFailureClass -Status 'conflict' -Rc $null)
    nonzero = (Get-SerialFailureClass -Status 'ok' -Rc 127)
})

# 2. Replay the original v55 fragment.  This is the same parser the harness uses.
$replayPath = Join-Path $TestOut 'replay.json'
& (Join-Path $PSScriptRoot 'stall_frame_replay.ps1') -Out $replayPath | Out-Null
if (-not (Test-Path -LiteralPath $replayPath)) { throw 'stall replay produced no output file' }
$replay = Read-Json $replayPath
$replayOk = (
    $replay.fragment.parser_at_end_status -eq 'missing' -and
    $null -eq $replay.fragment.parser_rc -and
    $replay.verdict.frame_accepted_as_success -eq $false -and
    $replay.fragment.prompt_inserted_into_echo -eq $true -and
    $replay.fragment.full_token_present -eq $false -and
    $replay.fragment.truncated_nonce_echo_present -eq $true -and
    $replay.tx.sends_with_this_nonce -eq 1 -and
    $replay.tx.resend_after_tx -eq 0 -and
    $replay.rx.count -eq 0 -and
    $replay.verdict.rc_fabricated -eq $false
)
Add-Case -Name 'original_stall_fragment_is_missing_not_success' -Ok $replayOk -Details $replay.fragment

# 3. Core probe first; a missing optional tail frame keeps page-check intact.
$orderOut = Join-Path $TestOut 'order-fail'
if (Test-Path -LiteralPath $orderOut) { Remove-Item -LiteralPath $orderOut -Recurse -Force }
New-Item -ItemType Directory -Force -Path $orderOut | Out-Null
$orderLog = Join-Path $orderOut 'order.log'
$pageCheckText = '{"ok":true,"url":"file:///usr/share/kiosk/official/index.html","recovery":{"status":"PASS"},"identity_verdict":"SAME"}'
$coreAction = {
    Add-Content -LiteralPath $orderLog -Value 'core'
    [System.IO.File]::WriteAllText((Join-Path $orderOut 'page-check.json'), $pageCheckText, [System.Text.UTF8Encoding]::new($false))
    [System.IO.File]::WriteAllText((Join-Path $orderOut 'navigation-result.json'), '{"ok":true,"outcome":"CONTENT_PRESENT"}', [System.Text.UTF8Encoding]::new($false))
    return [pscustomobject]@{ ok = $true }
}.GetNewClosure()
$optionalAction = {
    param($t, $timeout)
    Add-Content -LiteralPath $orderLog -Value ('optional:' + $t)
    if ($t -match 'tail') {
        return [pscustomobject]@{ status = 'missing'; rc = $null; raw = '__xk_rc=$?; echo _kylin-x:~# _XK4818959__rc=$__xk_rc' + "`n" }
    }
    return [pscustomobject]@{ status = 'ok'; rc = 0; raw = '__XK0000000__rc=0' + "`n" }
}.GetNewClosure()
$orderResult = Invoke-PostBootDiagnosticSequence -CoreProbe $coreAction `
    -OptionalCommands @('sh /tmp/xk-c1-perf-harvest.sh', 'tail -n 25 /tmp/perf.log', 'sh /tmp/xk-browser-identity-dump.sh') `
    -InvokeOptionalCommand $optionalAction -OptionalDeadlineSec 30 -OutDir $orderOut
$orderLines = @(Get-Content -LiteralPath $orderLog)
$pageCheckBytes = (Get-Item -LiteralPath (Join-Path $orderOut 'page-check.json')).Length
$phaseDoc = Read-Json (Join-Path $orderOut 'diagnostic-phase-order.json')
$optionalDoc = Read-Json (Join-Path $orderOut 'optional-phase.json')
$tailPath = Join-Path $orderOut 'optional-failure-tail.txt'
$tailOk = (Test-Path -LiteralPath $tailPath) -and
    ((Get-FileHash -LiteralPath $tailPath -Algorithm SHA256).Hash.ToLowerInvariant() -eq $optionalDoc.failure.tail_sha256)
$orderOk = (
    $orderResult.core.ok -eq $true -and
    $orderResult.optional.status -eq 'FAILED' -and
    $orderLines[0] -eq 'core' -and
    $orderLines[1] -eq 'optional:sh /tmp/xk-c1-perf-harvest.sh' -and
    $orderLines[2] -eq 'optional:tail -n 25 /tmp/perf.log' -and
    $orderLines.Count -eq 3 -and
    $pageCheckBytes -gt 0 -and
    $phaseDoc.status -eq 'CORE_OK_OPTIONAL_FAILED' -and
    $phaseDoc.order[0] -eq 'core-page-probe' -and
    $phaseDoc.order[1] -eq 'optional-serial' -and
    $optionalDoc.failure.classification -eq 'missing_completion_frame' -and
    $null -eq $optionalDoc.failure.rc -and
    $tailOk
)
Add-Case -Name 'core_before_optional_and_page_check_retained' -Ok $orderOk -Details ([pscustomobject]@{
    order = $orderLines
    page_check_bytes = $pageCheckBytes
    optional_status = $optionalDoc.status
    failure = $optionalDoc.failure
    tail_hash_matches = $tailOk
})

# 4. A core-probe failure is required: optional work never starts.
$coreFailOut = Join-Path $TestOut 'order-core-fail'
if (Test-Path -LiteralPath $coreFailOut) { Remove-Item -LiteralPath $coreFailOut -Recurse -Force }
New-Item -ItemType Directory -Force -Path $coreFailOut | Out-Null
$coreFailLog = Join-Path $coreFailOut 'optional-called.log'
$coreFailAction = {
    [System.IO.File]::WriteAllText((Join-Path $coreFailOut 'page-check.json'), '{"ok":false}', [System.Text.UTF8Encoding]::new($false))
    throw 'simulated core page-check failure'
}.GetNewClosure()
$optionalFailAction = {
    param($t, $timeout)
    Add-Content -LiteralPath $coreFailLog -Value $t
    return [pscustomobject]@{ status = 'ok'; rc = 0; raw = '' }
}.GetNewClosure()
$coreThrew = $false
try {
    Invoke-PostBootDiagnosticSequence -CoreProbe $coreFailAction `
        -OptionalCommands @('tail -n 25 /tmp/perf.log') -InvokeOptionalCommand $optionalFailAction `
        -OptionalDeadlineSec 10 -OutDir $coreFailOut | Out-Null
} catch {
    $coreThrew = $true
}
$coreFailDoc = Read-Json (Join-Path $coreFailOut 'diagnostic-phase-order.json')
$coreFailOk = (
    $coreThrew -and
    -not (Test-Path -LiteralPath $coreFailLog) -and
    -not (Test-Path -LiteralPath (Join-Path $coreFailOut 'optional-phase.json')) -and
    $coreFailDoc.status -eq 'CORE_FAILED' -and
    $coreFailDoc.optional_status -eq 'NOT_RUN' -and
    (Test-Path -LiteralPath (Join-Path $coreFailOut 'page-check.json'))
)
Add-Case -Name 'core_probe_failure_blocks_optional_phase' -Ok $coreFailOk -Details ([pscustomobject]@{
    core_threw = $coreThrew
    optional_called = (Test-Path -LiteralPath $coreFailLog)
    phase_status = $coreFailDoc.status
    optional_status = $coreFailDoc.optional_status
})

# 5. The optional phase has its own short deadline; later commands are skipped.
$deadlineOut = Join-Path $TestOut 'optional-deadline'
if (Test-Path -LiteralPath $deadlineOut) { Remove-Item -LiteralPath $deadlineOut -Recurse -Force }
New-Item -ItemType Directory -Force -Path $deadlineOut | Out-Null
$deadlineCalls = Join-Path $deadlineOut 'calls.log'
$deadlineCore = {
    [System.IO.File]::WriteAllText((Join-Path $deadlineOut 'page-check.json'), '{"ok":true}', [System.Text.UTF8Encoding]::new($false))
    [System.IO.File]::WriteAllText((Join-Path $deadlineOut 'navigation-result.json'), '{"ok":true}', [System.Text.UTF8Encoding]::new($false))
    return [pscustomobject]@{ ok = $true }
}.GetNewClosure()
$deadlineOptional = {
    param($t, $timeout)
    Add-Content -LiteralPath $deadlineCalls -Value $t
    Start-Sleep -Milliseconds 1300
    return [pscustomobject]@{ status = 'ok'; rc = 0; raw = '' }
}.GetNewClosure()
$deadlineSw = [System.Diagnostics.Stopwatch]::StartNew()
$deadlineResult = Invoke-PostBootDiagnosticSequence -CoreProbe $deadlineCore `
    -OptionalCommands @('slow-one', 'slow-two') -InvokeOptionalCommand $deadlineOptional `
    -OptionalDeadlineSec 1 -OutDir $deadlineOut
$deadlineSw.Stop()
$deadlineLines = @(Get-Content -LiteralPath $deadlineCalls)
$deadlineOk = (
    $deadlineResult.optional.status -eq 'DEADLINE' -and
    $deadlineLines.Count -eq 1 -and
    $deadlineSw.Elapsed.TotalSeconds -lt 8 -and
    (Test-Path -LiteralPath (Join-Path $deadlineOut 'page-check.json'))
)
Add-Case -Name 'optional_deadline_is_bounded_and_core_survives' -Ok $deadlineOk -Details ([pscustomobject]@{
    optional_status = $deadlineResult.optional.status
    calls = $deadlineLines
    elapsed_s = [math]::Round($deadlineSw.Elapsed.TotalSeconds, 2)
})

# Wrapper main-path helper: a real local child instead of xkwin.
function Invoke-WrapperMain {
    param([string]$Out, [string]$Child, [hashtable]$Extra = @{})
    if (Test-Path -LiteralPath $Out) { Remove-Item -LiteralPath $Out -Recurse -Force }
    $splat = @{
        Mode = 'recover'; OutDir = $Out; OfflineChildCommand = $Child
        DeadlineMin = 5; DrainSec = 2; OptionalDeadlineSec = 20; CommandTimeoutSec = 20
    }
    foreach ($k in $Extra.Keys) { $splat[$k] = $Extra[$k] }
    & $WrapperPath @splat | Out-Null
    return [int]$LASTEXITCODE
}
function New-ChildScript {
    param([string]$Name, [string]$Body, [string]$Out)
    $p = Join-Path $TestOut $Name
    $resolved = $Body.Replace('__OUT__', $Out).Replace('__COUNTER__', (Join-Path $TestOut 'boot-count.txt'))
    Set-Content -LiteralPath $p -Value $resolved -Encoding UTF8
    return ('-NoProfile -ExecutionPolicy Bypass -File "' + $p + '"')
}
$coreWrites = @'
$out = '__OUT__'
New-Item -ItemType Directory -Force -Path $out | Out-Null
[IO.File]::WriteAllText((Join-Path $out 'page-check.json'), '{"ok":true,"url":"file:///usr/share/kiosk/official/index.html","recovery":{"status":"PASS"},"identity_verdict":"SAME"}', [Text.UTF8Encoding]::new($false))
[IO.File]::WriteAllText((Join-Path $out 'navigation-result.json'), '{"ok":true,"outcome":"CONTENT_PRESENT","recovery":{"status":"PASS"}}', [Text.UTF8Encoding]::new($false))
'@
$coreWrites += "`n"

# 6. Core evidence retained when the optional phase reports a missing tail frame.
$deadOwner = Join-Path $TestOut 'dead-owner.json'
[pscustomobject]@{
    pid = 999999
    started_utc = (Get-Date).ToUniversalTime().ToString('o')
    executable = 'C:\Program Files\qemu\qemu-system-aarch64.exe'
} | ConvertTo-Json | Set-Content -LiteralPath $deadOwner -Encoding UTF8
$retainOut = Join-Path $TestOut 'wrapper-core-retained'
$retainBody = $coreWrites + @'
[IO.File]::WriteAllText((Join-Path $out 'optional-phase.json'), '{"status":"FAILED","failure":{"classification":"missing_completion_frame","frame_status":"missing","rc":null},"core_evidence_kept":true}', [Text.UTF8Encoding]::new($false))
exit 0
'@
$retainChild = New-ChildScript -Name 'child-core-retained.ps1' -Body $retainBody -Out $retainOut
$retainCode = Invoke-WrapperMain -Out $retainOut -Child $retainChild -Extra @{ OwnerPath = (Join-Path $TestOut 'dead-owner.json') }
$retainDiag = Read-Json (Join-Path $retainOut 'diag-run.json')
$retainOk = (
    $retainCode -eq 0 -and
    $retainDiag.core_page_evidence_ok -eq $true -and
    $retainDiag.optional_phase.status -eq 'FAILED' -and
    $retainDiag.probe_first -eq $true -and
    $retainDiag.boot_attempts -eq 1 -and
    $retainDiag.pre_probe_serial_steps -eq 0 -and
    (Test-Path -LiteralPath (Join-Path $retainOut 'page-check.json')) -and
    $retainDiag.formal_release_allowed -eq $true
)
Add-Case -Name 'wrapper_optional_failure_keeps_core_evidence' -Ok $retainOk -Details ([pscustomobject]@{
    exit = $retainCode
    core_ok = $retainDiag.core_page_evidence_ok
    optional = $retainDiag.optional_phase.status
    release = $retainDiag.formal_release_allowed
})

# 7. Real nonzero child exit is preserved and blocks release.
$nonzeroOut = Join-Path $TestOut 'wrapper-nonzero'
$nonzeroBody = $coreWrites + "exit 7`n"
$nonzeroChild = New-ChildScript -Name 'child-nonzero.ps1' -Body $nonzeroBody -Out $nonzeroOut
$nonzeroCode = Invoke-WrapperMain -Out $nonzeroOut -Child $nonzeroChild -Extra @{ OwnerPath = (Join-Path $TestOut 'dead-owner.json') }
$nonzeroDiag = Read-Json (Join-Path $nonzeroOut 'diag-run.json')
$nonzeroOk = (
    $nonzeroCode -eq 7 -and
    $nonzeroDiag.harness_exit_measured -eq 7 -and
    $nonzeroDiag.exit_effective -eq 7 -and
    $nonzeroDiag.child_exit_zero -eq $false -and
    $nonzeroDiag.formal_release_allowed -eq $false -and
    @($nonzeroDiag.release_blockers) -contains 'child_exit_nonzero'
)
Add-Case -Name 'wrapper_preserves_real_nonzero_exit' -Ok $nonzeroOk -Details ([pscustomobject]@{
    exit = $nonzeroCode
    measured = $nonzeroDiag.harness_exit_measured
    blockers = @($nonzeroDiag.release_blockers)
    release = $nonzeroDiag.formal_release_allowed
})

# 8. A necessary step with no completion frame exits bounded and keeps partial output.
$boundedOut = Join-Path $TestOut 'wrapper-required-bounded'
$boundedBody = @'
Write-Output 'boot-step-pending-no-completion-frame'
Start-Sleep -Seconds 30
'@
$boundedChild = New-ChildScript -Name 'child-required-hang.ps1' -Body $boundedBody -Out $boundedOut
$boundedCode = Invoke-WrapperMain -Out $boundedOut -Child $boundedChild `
    -Extra @{ OwnerPath = (Join-Path $TestOut 'dead-owner.json'); OfflineDeadlineSec = 2 }
$boundedDiag = Read-Json (Join-Path $boundedOut 'diag-run.json')
$boundedHarness = Get-Content -LiteralPath (Join-Path $boundedOut 'harness.out.txt') -Raw
$boundedOk = (
    $boundedCode -eq 124 -and
    $boundedDiag.timed_out -eq $true -and
    $boundedDiag.formal_release_allowed -eq $false -and
    @($boundedDiag.release_blockers) -contains 'core_page_evidence_missing' -and
    $boundedHarness -match 'boot-step-pending-no-completion-frame'
)
Add-Case -Name 'wrapper_required_step_no_frame_is_bounded' -Ok $boundedOk -Details ([pscustomobject]@{
    exit = $boundedCode
    timed_out = $boundedDiag.timed_out
    blockers = @($boundedDiag.release_blockers)
    partial_log_ok = [bool]($boundedHarness -match 'boot-step-pending')
})

# 9. Exactly one child boot per wrapper invocation, including the timeout path.
$counterPath = Join-Path $TestOut 'boot-count.txt'
if (Test-Path -LiteralPath $counterPath) { Remove-Item -LiteralPath $counterPath -Force }
$oneOut = Join-Path $TestOut 'wrapper-one-boot'
$oneBody = @'
$c = '__COUNTER__'
$n = 0
if (Test-Path -LiteralPath $c) { $n = [int](Get-Content -LiteralPath $c -Raw).Trim() }
Set-Content -LiteralPath $c -Value ([string]($n + 1)) -Encoding ascii
Start-Sleep -Seconds 30
'@
$oneChild = New-ChildScript -Name 'child-one-boot.ps1' -Body $oneBody -Out $oneOut
$oneCode = Invoke-WrapperMain -Out $oneOut -Child $oneChild `
    -Extra @{ OwnerPath = (Join-Path $TestOut 'dead-owner.json'); OfflineDeadlineSec = 2 }
$oneCount = if (Test-Path -LiteralPath $counterPath) { [int](Get-Content -LiteralPath $counterPath -Raw).Trim() } else { 0 }
$oneDiag = Read-Json (Join-Path $oneOut 'diag-run.json')
$oneOk = ($oneCount -eq 1 -and $oneCode -eq 124 -and $oneDiag.boot_attempts -eq 1)
Add-Case -Name 'wrapper_boots_once_no_retry' -Ok $oneOk -Details ([pscustomobject]@{
    boot_counter = $oneCount
    exit = $oneCode
    diag_boot_attempts = $oneDiag.boot_attempts
})

# 10. The static plan has no pre-probe serial step and core before optional.
$plan = Read-Json (Join-Path $retainOut 'entry-plan.json')
$coreIndex = [array]::IndexOf(@($plan.phase_order), 'core-page-probe')
$optionalIndex = [array]::IndexOf(@($plan.phase_order), 'optional-serial')
$planOk = (
    $plan.probe_first -eq $true -and
    $plan.boot_count_expected -eq 1 -and
    $plan.pre_probe_serial_steps -eq 0 -and
    $coreIndex -ge 0 -and $optionalIndex -gt $coreIndex -and
    (@($plan.optional.commands) -join ';') -match 'tail -n 25 /tmp/perf.log'
)
Add-Case -Name 'entry_plan_puts_core_probe_before_optional_tail' -Ok $planOk -Details ([pscustomobject]@{
    phase_order = @($plan.phase_order)
    pre_probe_serial_steps = $plan.pre_probe_serial_steps
    optional_commands = @($plan.optional.commands)
})

# 11. xkwin is wired to the same order: the post-boot sequence is called
#     before the historical -Key loop and the old page-probe block is skipped.
$hostSource = Get-Content -LiteralPath (Join-Path $repo 'host\xkwin.ps1') -Raw
$seqCall = $hostSource.IndexOf('Invoke-PostBootDiagnosticSequence -CoreProbe { Invoke-PageProbeGate -Phase ''core'' }')
$specsAfter = $hostSource.IndexOf('$specs = if ($probeFirstDone)')
$oldProbeGuard = $hostSource.IndexOf('if ($PageProbeMode -and -not $probeFirstDone)')
$integrationOk = ($seqCall -ge 0 -and $specsAfter -gt $seqCall -and $oldProbeGuard -gt $seqCall -and
    $hostSource.Contains('if ($ProbeFirst -and -not $PageProbeMode)') -and
    $hostSource.Contains('Get-SerialFailureClass') -and
    $hostSource.Contains('serial-failure-first.json') -and
    $hostSource.Contains('resend_attempted = $false'))
Add-Case -Name 'xkwin_probe_first_sequence_is_wired' -Ok $integrationOk -Details ([pscustomobject]@{
    sequence_call_index = $seqCall
    key_loop_guard_index = $specsAfter
    final_probe_guard_index = $oldProbeGuard
})

# 12. The wrapper still has a clean static check mode.
$checkOutput = & pwsh -NoProfile -ExecutionPolicy Bypass -File $WrapperPath -CheckOnly 2>&1
$checkCode = [int]$LASTEXITCODE
$checkOk = ($checkCode -eq 0 -and ($checkOutput -join "`n") -match 'check-ok v5' -and ($checkOutput -join "`n") -match 'probeFirst=True')
Add-Case -Name 'wrapper_checkonly_reports_probe_first' -Ok $checkOk -Details ([pscustomobject]@{
    exit = $checkCode
    output = ($checkOutput -join "`n")
})

# 13. The optional invoker must not use GetNewClosure(): a closure's own module
#     scope makes $script:lastGuestCommandStatus/Rc/lastSerialFailure read back
#     as $null instead of the values Invoke-GuestCommand just wrote.
$invokerStart = $hostSource.IndexOf('$optionalInvoker = {')
$invokerEnd = $hostSource.IndexOf('Write-Host "`n=== core page probe', $invokerStart)
$invokerText = if ($invokerStart -ge 0 -and $invokerEnd -gt $invokerStart) {
    $hostSource.Substring($invokerStart, $invokerEnd - $invokerStart)
} else { '' }
$invokerScopeOk = (
    $invokerStart -ge 0 -and $invokerEnd -gt $invokerStart -and
    -not $invokerText.Contains('.GetNewClosure()') -and
    $invokerText.Contains('$script:lastGuestCommandStatus') -and
    $invokerText.Contains('$script:lastGuestCommandRc') -and
    $invokerText.Contains('$script:lastSerialFailure')
)
Add-Case -Name 'probe_first_optional_invoker_keeps_script_scope' -Ok $invokerScopeOk -Details ([pscustomobject]@{
    invoker_start_index = $invokerStart
    invoker_end_index = $invokerEnd
    has_getnewclosure = $invokerText.Contains('.GetNewClosure()')
    has_script_status = $invokerText.Contains('$script:lastGuestCommandStatus')
    has_script_failure = $invokerText.Contains('$script:lastSerialFailure')
})

$passed = @($results | Where-Object { $_.ok }).Count
$failed = @($results | Where-Object { -not $_.ok }).Count
$doc = [pscustomobject]@{
    schema = 'xk-serial-decouple-selftest/1'
    generated_at = (Get-Date).ToUniversalTime().ToString('o')
    wrapper = $WrapperPath
    wrapper_sha256 = (Get-FileHash -LiteralPath $WrapperPath -Algorithm SHA256).Hash.ToLowerInvariant()
    out_dir = $TestOut
    cases = @($results)
    passed = $passed
    failed = $failed
    all_ok = ($failed -eq 0)
}
Write-Json (Join-Path $TestOut 'verification.json') $doc
Write-Output ("selftest passed={0} failed={1}" -f $passed, $failed)
if ($failed -ne 0) { exit 1 }
exit 0

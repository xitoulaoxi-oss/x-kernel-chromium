# Offline regression for run-nav-v4.ps1.
# No VM, no QEMU, no guest: short local child processes plus synthetic
# qemu-owner.json records.  The wrapper main path is exercised with
# -OfflineChildCommand / -OfflineDeadlineSec / -OfflineCleanupKill.
# v4 adds: nonzero child exit blocks formal release; owner recheck unavailable
# is an explicit UNVERIFIED result that refuses the kill; explicit PID reuse,
# cleanup failure and legal NOT_RUNNING cases remain covered.
param(
  [string]$TestOut = '',
  [string]$WrapperPath = '',
  [switch]$KeepChildren
)
$ErrorActionPreference = 'Stop'
if (-not $WrapperPath) {
  $WrapperPath = Join-Path $PSScriptRoot '..\experiments\FINALS-RUNS\20261107T1608Z\continue-v46-nav-gate\run-nav-v4.ps1'
}
$WrapperPath = [System.IO.Path]::GetFullPath($WrapperPath)
if (-not (Test-Path -LiteralPath $WrapperPath)) { throw "wrapper not found: $WrapperPath" }
if (-not $TestOut) {
  $TestOut = Join-Path (Split-Path $WrapperPath -Parent) 'wrapper-selftest'
}
New-Item -ItemType Directory -Force -Path $TestOut | Out-Null
. $WrapperPath -LibraryOnly

$results = New-Object System.Collections.ArrayList
function Add-Case {
  param([string]$Name, [bool]$Ok, $Details)
  $row = [pscustomobject]@{ name = $Name; ok = $Ok; details = $Details }
  [void]$results.Add($row)
  $flag = if ($Ok) { 'PASS' } else { 'FAIL' }
  Write-Output ("[{0}] {1}" -f $flag, $Name)
  if (-not $Ok) { Write-Output ("       " + ($Details | ConvertTo-Json -Compress -Depth 6)) }
}

# 1. Normal exit: capture the real code and both streams.
$normal = Invoke-SupervisedChild -FilePath 'powershell.exe' `
  -Arguments '-NoProfile -Command "Write-Output ''normal-line''; [Console]::Error.WriteLine(''err-line''); exit 7"' `
  -DeadlineMs 10000 -DrainMs 3000
$ok = ($normal.started -and $normal.exited -and -not $normal.timed_out -and
  $normal.exit_code -eq 7 -and $normal.stdout -match 'normal-line' -and
  $normal.stderr -match 'err-line' -and -not $normal.output_drain_timeout)
Add-Case -Name 'normal_exit_code_and_streams' -Ok $ok -Details ([pscustomobject]@{
  exit_code = $normal.exit_code; timed_out = $normal.timed_out; drain_timeout = $normal.output_drain_timeout
  stdout_ok = [bool]($normal.stdout -match 'normal-line'); stderr_ok = [bool]($normal.stderr -match 'err-line')
  elapsed_s = $normal.elapsed_s
})

# 2. Deadline: a 30 s child must be killed within the bounded window, and the
#    line it printed before sleeping must survive in the partial log.
$timeout = Invoke-SupervisedChild -FilePath 'powershell.exe' `
  -Arguments '-NoProfile -Command "Write-Output ''before-timeout''; Start-Sleep -Seconds 30"' `
  -DeadlineMs 2000 -DrainMs 2000
$ok = ($timeout.started -and $timeout.timed_out -and $timeout.exited -and
  $timeout.kill_issued -and $timeout.elapsed_s -lt 15 -and
  $timeout.stdout -match 'before-timeout' -and $timeout.stdout_partial)
Add-Case -Name 'deadline_kills_child_and_keeps_partial_log' -Ok $ok -Details ([pscustomobject]@{
  timed_out = $timeout.timed_out; exited = $timeout.exited; kill_issued = $timeout.kill_issued
  exit_code = $timeout.exit_code; elapsed_s = $timeout.elapsed_s; kill_error = $timeout.kill_error
  stdout_ok = [bool]($timeout.stdout -match 'before-timeout'); partial = $timeout.stdout_partial
})

# 3. Parent exits 0 but a grandchild inherits and holds the stdout pipe.  The
#    wrapper must not block; it must close the read end and flag the loss while
#    keeping the parent's line.
$holdScript = Join-Path $TestOut 'holdpipe-child.ps1'
$holdPidFile = Join-Path $TestOut 'holdpipe-grandchild.pid'
$holdBody = @'
$p = Start-Process -FilePath powershell.exe -ArgumentList '-NoProfile','-Command','Start-Sleep -Seconds 30' -NoNewWindow -PassThru
Set-Content -LiteralPath '__PIDFILE__' -Value $p.Id -Encoding ascii
Write-Output "parent-done pid=$($p.Id)"
exit 0
'@.Replace('__PIDFILE__', $holdPidFile)
Set-Content -LiteralPath $holdScript -Value $holdBody -Encoding UTF8
$hold = Invoke-SupervisedChild -FilePath 'powershell.exe' `
  -Arguments ('-NoProfile -ExecutionPolicy Bypass -File "' + $holdScript + '"') `
  -DeadlineMs 15000 -DrainMs 2000
$holdOk = ($hold.started -and $hold.exited -and -not $hold.timed_out -and
  $hold.exit_code -eq 0 -and $hold.output_drain_timeout -and $hold.elapsed_s -lt 15 -and
  $hold.stdout -match 'parent-done')
Add-Case -Name 'parent_exit_with_open_output_pipe_is_bounded' -Ok $holdOk -Details ([pscustomobject]@{
  exited = $hold.exited; timed_out = $hold.timed_out; exit_code = $hold.exit_code
  output_drain_timeout = $hold.output_drain_timeout; stdout_captured = $hold.stdout_captured
  stdout_ok = [bool]($hold.stdout -match 'parent-done'); elapsed_s = $hold.elapsed_s
})
if (Test-Path -LiteralPath $holdPidFile) {
  $gpid = [int](Get-Content -LiteralPath $holdPidFile -Raw).Trim()
  if (-not $KeepChildren) {
    Get-Process -Id $gpid -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
  }
  Add-Case -Name 'holdpipe_grandchild_cleaned' -Ok $true -Details ([pscustomobject]@{ grandchild_pid = $gpid; kept = [bool]$KeepChildren })
}

# 4. Owner record: correct name/path but wrong start time must be a mismatch.
$me = Get-Process -Id $PID
$myPath = $me.Path
$myStart = $me.StartTime.ToUniversalTime().ToString('o')
$mismatchStart = Join-Path $TestOut 'qemu-owner-wrong-start.json'
[pscustomobject]@{
  pid = $PID
  started_utc = ([datetime]::Parse($myStart).AddHours(-3).ToString('o'))
  executable = $myPath
} | ConvertTo-Json | Set-Content -LiteralPath $mismatchStart -Encoding UTF8
$ownerStart = Test-QemuOwnerRecord -Path $mismatchStart -NamePattern ($me.ProcessName + '*') -ToleranceSec 2
$ok = ($ownerStart.status -eq 'MISMATCH' -and $ownerStart.start_match -eq $false -and
  $ownerStart.path_match -eq $true -and -not $ownerStart.would_kill)
Add-Case -Name 'owner_start_mismatch_refuses_kill' -Ok $ok -Details $ownerStart

# 5. Owner record: correct PID/start/path is matched (no kill is performed here).
$matched = Join-Path $TestOut 'qemu-owner-matched.json'
[pscustomobject]@{ pid = $PID; started_utc = $myStart; executable = $myPath } |
  ConvertTo-Json | Set-Content -LiteralPath $matched -Encoding UTF8
$ownerMatched = Test-QemuOwnerRecord -Path $matched -NamePattern ($me.ProcessName + '*') -ToleranceSec 2
$ok = ($ownerMatched.status -eq 'MATCHED' -and $ownerMatched.start_match -eq $true -and
  $ownerMatched.path_match -eq $true -and $ownerMatched.would_kill)
Add-Case -Name 'owner_pid_start_path_match' -Ok $ok -Details $ownerMatched

# 6. Owner record: correct PID/start but a different executable must refuse kill.
$wrongExe = Join-Path $TestOut 'qemu-owner-wrong-exe.json'
[pscustomobject]@{ pid = $PID; started_utc = $myStart; executable = 'C:\not-qemu\not-qemu.exe' } |
  ConvertTo-Json | Set-Content -LiteralPath $wrongExe -Encoding UTF8
$ownerExe = Test-QemuOwnerRecord -Path $wrongExe -NamePattern ($me.ProcessName + '*') -ToleranceSec 2
$ok = ($ownerExe.status -eq 'MISMATCH' -and $ownerExe.path_match -eq $false -and
  $ownerExe.start_match -eq $true -and -not $ownerExe.would_kill)
Add-Case -Name 'owner_executable_mismatch_refuses_kill' -Ok $ok -Details $ownerExe

# 7. A missing owner file is ABSENT, never a kill and never a formal release.
$ownerAbsent = Test-QemuOwnerRecord -Path (Join-Path $TestOut 'does-not-exist.json') -NamePattern 'qemu*' -ToleranceSec 2
$ok = ($ownerAbsent.status -eq 'ABSENT' -and -not $ownerAbsent.would_kill)
Add-Case -Name 'owner_record_absent_is_explicit' -Ok $ok -Details $ownerAbsent

# 8. Owner recheck unavailable: the live process name and path match, but the
#    recorded start time cannot be parsed.  This must be UNVERIFIED, never a
#    kill and never a formal release.
$unverifiedOwner = Join-Path $TestOut 'qemu-owner-unverified.json'
[pscustomobject]@{ pid = $PID; started_utc = 'not-a-timestamp'; executable = $myPath } |
  ConvertTo-Json | Set-Content -LiteralPath $unverifiedOwner -Encoding UTF8
$ownerUnverified = Test-QemuOwnerRecord -Path $unverifiedOwner -NamePattern ($me.ProcessName + '*') -ToleranceSec 2
$ok = ($ownerUnverified.status -eq 'UNVERIFIED' -and $ownerUnverified.start_match -eq $null -and
  $ownerUnverified.path_match -eq $true -and -not $ownerUnverified.would_kill)
Add-Case -Name 'owner_recheck_unavailable_is_unverified' -Ok $ok -Details $ownerUnverified

# 9. Legal no-residue: owner record exists but the PID is gone -> NOT_RUNNING.
$deadOwner = Join-Path $TestOut 'qemu-owner-not-running.json'
[pscustomobject]@{ pid = 999999; started_utc = $myStart; executable = 'C:\Program Files\qemu\qemu-system-aarch64.exe' } |
  ConvertTo-Json | Set-Content -LiteralPath $deadOwner -Encoding UTF8
$ownerNotRunning = Test-QemuOwnerRecord -Path $deadOwner -NamePattern 'qemu*' -ToleranceSec 2
$ok = ($ownerNotRunning.status -eq 'NOT_RUNNING' -and -not $ownerNotRunning.would_kill)
Add-Case -Name 'owner_pid_gone_is_legal_not_running' -Ok $ok -Details $ownerNotRunning

# Main-path helper: short local child instead of xkwin.
function Invoke-WrapperMain {
  param([string]$Out, [string]$Child, [hashtable]$Extra = @{})
  if (Test-Path -LiteralPath $Out) { Remove-Item -LiteralPath $Out -Recurse -Force }
  $splat = @{
    Mode = 'snapshot'
    OutDir = $Out
    OfflineChildCommand = $Child
    DeadlineMin = 5
    DrainSec = 2
  }
  foreach ($k in $Extra.Keys) { $splat[$k] = $Extra[$k] }
  & $WrapperPath @splat | Out-Null
  return [int]$LASTEXITCODE
}

# 10. Positive release: child exit 0 plus a legal NOT_RUNNING owner record.
$mainNormalDir = Join-Path $TestOut 'main-normal'
$mainNormalCmd = '-NoProfile -Command "Write-Output main-normal; exit 0"'
$mainNormalCode = Invoke-WrapperMain -Out $mainNormalDir -Child $mainNormalCmd `
  -Extra @{ OwnerPath = $deadOwner }
$mainNormalDiag = Get-Content -LiteralPath (Join-Path $mainNormalDir 'diag-run.json') -Raw | ConvertFrom-Json
$mainNormalOut = Get-Content -LiteralPath (Join-Path $mainNormalDir 'harness.out.txt') -Raw
$ok = ($mainNormalCode -eq 0 -and $mainNormalDiag.run_status -eq 'COMPLETED' -and
  $mainNormalDiag.harness_exit_measured -eq 0 -and $mainNormalDiag.exit_effective -eq 0 -and
  $mainNormalDiag.qemu_cleanup_status -eq 'NOT_RUNNING' -and
  $mainNormalDiag.formal_release_allowed -eq $true -and
  @($mainNormalDiag.release_blockers).Count -eq 0 -and
  (Test-Path -LiteralPath (Join-Path $mainNormalDir 'run-stages.json')) -and
  $mainNormalOut -match 'main-normal')
Add-Case -Name 'main_normal_exit_zero_with_not_running_owner_is_releasable' -Ok $ok -Details ([pscustomobject]@{
  wrapper_exit = $mainNormalCode; run_status = $mainNormalDiag.run_status
  measured = $mainNormalDiag.harness_exit_measured; effective = $mainNormalDiag.exit_effective
  cleanup_status = $mainNormalDiag.qemu_cleanup_status; release = $mainNormalDiag.formal_release_allowed
  blockers = @($mainNormalDiag.release_blockers)
  harness_out_ok = [bool]($mainNormalOut -match 'main-normal')
})

# 11. Nonzero child exit with clean owner/cleanup must NOT be a formal release.
#     This is the targeted regression for the v4.5 exit-3 mismatch.
$mainNonzeroDir = Join-Path $TestOut 'main-nonzero'
$mainNonzeroCmd = '-NoProfile -Command "Write-Output main-nonzero; exit 3"'
$mainNonzeroCode = Invoke-WrapperMain -Out $mainNonzeroDir -Child $mainNonzeroCmd `
  -Extra @{ OwnerPath = $deadOwner }
$mainNonzeroDiag = Get-Content -LiteralPath (Join-Path $mainNonzeroDir 'diag-run.json') -Raw | ConvertFrom-Json
$mainNonzeroOut = Get-Content -LiteralPath (Join-Path $mainNonzeroDir 'harness.out.txt') -Raw
$ok = ($mainNonzeroCode -eq 3 -and $mainNonzeroDiag.run_status -eq 'COMPLETED' -and
  $mainNonzeroDiag.harness_exit_measured -eq 3 -and $mainNonzeroDiag.exit_effective -eq 3 -and
  $mainNonzeroDiag.qemu_cleanup_status -eq 'NOT_RUNNING' -and
  $mainNonzeroDiag.formal_release_allowed -eq $false -and
  $mainNonzeroDiag.formal_release_requires_zero_exit -eq $true -and
  $mainNonzeroDiag.child_exit_zero -eq $false -and
  (@($mainNonzeroDiag.release_blockers) -contains 'child_exit_nonzero') -and
  $mainNonzeroOut -match 'main-nonzero')
Add-Case -Name 'main_nonzero_exit_blocks_formal_release' -Ok $ok -Details ([pscustomobject]@{
  wrapper_exit = $mainNonzeroCode; run_status = $mainNonzeroDiag.run_status
  measured = $mainNonzeroDiag.harness_exit_measured; effective = $mainNonzeroDiag.exit_effective
  cleanup_status = $mainNonzeroDiag.qemu_cleanup_status; release = $mainNonzeroDiag.formal_release_allowed
  child_exit_zero = $mainNonzeroDiag.child_exit_zero
  blockers = @($mainNonzeroDiag.release_blockers)
  harness_out_ok = [bool]($mainNonzeroOut -match 'main-nonzero')
})

# 12. Timeout main path: exit 124, partial log and measured child code kept.
$mainTimeoutDir = Join-Path $TestOut 'main-timeout'
$mainTimeoutCmd = '-NoProfile -Command "Write-Output partial-before-timeout; Start-Sleep -Seconds 30"'
$mainTimeoutCode = Invoke-WrapperMain -Out $mainTimeoutDir -Child $mainTimeoutCmd `
  -Extra @{ OwnerPath = $deadOwner; OfflineDeadlineSec = 2 }
$mainTimeoutDiag = Get-Content -LiteralPath (Join-Path $mainTimeoutDir 'diag-run.json') -Raw | ConvertFrom-Json
$mainTimeoutOut = Get-Content -LiteralPath (Join-Path $mainTimeoutDir 'harness.out.txt') -Raw
$ok = ($mainTimeoutCode -eq 124 -and $mainTimeoutDiag.run_status -eq 'TIMEOUT' -and
  $mainTimeoutDiag.timed_out -eq $true -and $mainTimeoutDiag.formal_release_allowed -eq $false -and
  $mainTimeoutDiag.release_blockers -contains 'child_timeout' -and
  $mainTimeoutOut -match 'partial-before-timeout')
Add-Case -Name 'main_timeout_keeps_partial_log_and_blocks_release' -Ok $ok -Details ([pscustomobject]@{
  wrapper_exit = $mainTimeoutCode; run_status = $mainTimeoutDiag.run_status
  timed_out = $mainTimeoutDiag.timed_out; release = $mainTimeoutDiag.formal_release_allowed
  blockers = @($mainTimeoutDiag.release_blockers); partial_ok = [bool]($mainTimeoutOut -match 'partial-before-timeout')
})

# 13. Open-pipe main path: exit 125 and OUTPUT_DRAIN_TIMEOUT.
$mainHoldDir = Join-Path $TestOut 'main-holdpipe'
$mainHoldCmd = '-NoProfile -ExecutionPolicy Bypass -File "' + $holdScript + '"'
$mainHoldCode = Invoke-WrapperMain -Out $mainHoldDir -Child $mainHoldCmd `
  -Extra @{ OwnerPath = $deadOwner }
$mainHoldDiag = Get-Content -LiteralPath (Join-Path $mainHoldDir 'diag-run.json') -Raw | ConvertFrom-Json
$ok = ($mainHoldCode -eq 125 -and $mainHoldDiag.run_status -eq 'OUTPUT_DRAIN_TIMEOUT' -and
  $mainHoldDiag.output_drain_timeout -eq $true -and $mainHoldDiag.formal_release_allowed -eq $false)
Add-Case -Name 'main_open_pipe_returns_bounded_tool_error' -Ok $ok -Details ([pscustomobject]@{
  wrapper_exit = $mainHoldCode; run_status = $mainHoldDiag.run_status
  output_drain_timeout = $mainHoldDiag.output_drain_timeout
})
if (Test-Path -LiteralPath $holdPidFile) {
  $gpid2 = [int](Get-Content -LiteralPath $holdPidFile -Raw).Trim()
  if (-not $KeepChildren) {
    Get-Process -Id $gpid2 -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
  }
}

# 14. Owner mismatch / PID reuse: exit 126 and no kill.
$mainOwnerPath = Join-Path $TestOut 'main-owner-mismatch.json'
[pscustomobject]@{
  pid = $PID
  started_utc = ([datetime]::Parse($myStart).AddHours(-3).ToString('o'))
  executable = $myPath
} | ConvertTo-Json | Set-Content -LiteralPath $mainOwnerPath -Encoding UTF8
$mainOwnerDir = Join-Path $TestOut 'main-owner-mismatch'
$mainOwnerCode = Invoke-WrapperMain -Out $mainOwnerDir `
  -Child '-NoProfile -Command "exit 0"' `
  -Extra @{ OwnerPath = $mainOwnerPath; ProcessNamePattern = ($me.ProcessName + '*') }
$mainOwnerDiag = Get-Content -LiteralPath (Join-Path $mainOwnerDir 'diag-run.json') -Raw | ConvertFrom-Json
$ok = ($mainOwnerCode -eq 126 -and $mainOwnerDiag.run_status -eq 'OWNER_MISMATCH' -and
  $mainOwnerDiag.qemu_owner_status -eq 'MISMATCH' -and
  $mainOwnerDiag.qemu_cleanup.attempted -eq $false -and
  $mainOwnerDiag.formal_release_allowed -eq $false)
Add-Case -Name 'main_owner_mismatch_returns_tool_error_without_kill' -Ok $ok -Details ([pscustomobject]@{
  wrapper_exit = $mainOwnerCode; run_status = $mainOwnerDiag.run_status
  owner_status = $mainOwnerDiag.qemu_owner_status; cleanup_attempted = $mainOwnerDiag.qemu_cleanup.attempted
})

# 15. Owner recheck unavailable at the main path: exit 126, explicit
#     OWNER_UNVERIFIED, no kill attempt and no formal release.
$mainUnverifiedDir = Join-Path $TestOut 'main-owner-unverified'
$mainUnverifiedCode = Invoke-WrapperMain -Out $mainUnverifiedDir `
  -Child '-NoProfile -Command "exit 0"' `
  -Extra @{ OwnerPath = $unverifiedOwner; ProcessNamePattern = ($me.ProcessName + '*') }
$mainUnverifiedDiag = Get-Content -LiteralPath (Join-Path $mainUnverifiedDir 'diag-run.json') -Raw | ConvertFrom-Json
$ok = ($mainUnverifiedCode -eq 126 -and $mainUnverifiedDiag.run_status -eq 'OWNER_UNVERIFIED' -and
  $mainUnverifiedDiag.qemu_owner_status -eq 'UNVERIFIED' -and
  $mainUnverifiedDiag.qemu_cleanup.attempted -eq $false -and
  $mainUnverifiedDiag.formal_release_allowed -eq $false -and
  $mainUnverifiedDiag.release_blockers -contains 'owner_unverified')
Add-Case -Name 'main_owner_unverified_blocks_release_without_kill' -Ok $ok -Details ([pscustomobject]@{
  wrapper_exit = $mainUnverifiedCode; run_status = $mainUnverifiedDiag.run_status
  owner_status = $mainUnverifiedDiag.qemu_owner_status; cleanup_attempted = $mainUnverifiedDiag.qemu_cleanup.attempted
  release = $mainUnverifiedDiag.formal_release_allowed; blockers = @($mainUnverifiedDiag.release_blockers)
})

# 16. Owner file missing: exit 126, explicit OWNER_ABSENT, no release.
$mainAbsentDir = Join-Path $TestOut 'main-owner-absent'
$mainAbsentCode = Invoke-WrapperMain -Out $mainAbsentDir -Child '-NoProfile -Command "exit 0"'
$mainAbsentDiag = Get-Content -LiteralPath (Join-Path $mainAbsentDir 'diag-run.json') -Raw | ConvertFrom-Json
$ok = ($mainAbsentCode -eq 126 -and $mainAbsentDiag.run_status -eq 'OWNER_ABSENT' -and
  $mainAbsentDiag.qemu_owner_status -eq 'ABSENT' -and
  $mainAbsentDiag.formal_release_allowed -eq $false -and
  $mainAbsentDiag.release_blockers -contains 'owner_record_absent')
Add-Case -Name 'main_owner_absent_blocks_release' -Ok $ok -Details ([pscustomobject]@{
  wrapper_exit = $mainAbsentCode; run_status = $mainAbsentDiag.run_status
  owner_status = $mainAbsentDiag.qemu_owner_status; release = $mainAbsentDiag.formal_release_allowed
  blockers = @($mainAbsentDiag.release_blockers)
})

# 17. Cleanup failure: the owner record matches a real dummy process, but the
#     injected kill action throws.  The wrapper must report CLEANUP_FAILED and
#     exit 127, and the dummy is then removed by the test itself.
$dummy = Start-Process -FilePath 'powershell.exe' `
  -ArgumentList '-NoProfile','-Command','Start-Sleep -Seconds 30' `
  -PassThru -WindowStyle Hidden
try {
  $dummyStart = $dummy.StartTime.ToUniversalTime().ToString('o')
  # .Path can be unavailable to this sandboxed test process; the child is the
  # stock Windows PowerShell executable, and the wrapper will verify the live
  # path against this record.
  $dummyPath = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
  $cleanupOwner = Join-Path $TestOut 'qemu-owner-cleanup-fail.json'
  [pscustomobject]@{ pid = $dummy.Id; started_utc = $dummyStart; executable = $dummyPath } |
    ConvertTo-Json | Set-Content -LiteralPath $cleanupOwner -Encoding UTF8
  $killFail = { param($p) throw 'simulated access denied' }
  $cleanupDir = Join-Path $TestOut 'main-cleanup-fail'
  $cleanupCode = Invoke-WrapperMain -Out $cleanupDir -Child '-NoProfile -Command "exit 0"' `
    -Extra @{ OwnerPath = $cleanupOwner; ProcessNamePattern = 'powershell*'; OfflineCleanupKill = $killFail }
  $cleanupDiag = Get-Content -LiteralPath (Join-Path $cleanupDir 'diag-run.json') -Raw | ConvertFrom-Json
  $ok = ($cleanupCode -eq 127 -and $cleanupDiag.run_status -eq 'CLEANUP_FAILED' -and
    $cleanupDiag.qemu_cleanup.status -eq 'KILL_ERROR' -and
    $cleanupDiag.formal_release_allowed -eq $false -and
    $cleanupDiag.release_blockers -contains 'cleanup_failed')
  Add-Case -Name 'main_cleanup_failure_blocks_release' -Ok $ok -Details ([pscustomobject]@{
    wrapper_exit = $cleanupCode; run_status = $cleanupDiag.run_status
    cleanup_status = $cleanupDiag.qemu_cleanup.status; release = $cleanupDiag.formal_release_allowed
    blockers = @($cleanupDiag.release_blockers)
  })
} finally {
  Get-Process -Id $dummy.Id -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
}

$passed = @($results | Where-Object { $_.ok }).Count
$failed = @($results | Where-Object { -not $_.ok }).Count
$doc = [pscustomobject]@{
  schema = 'xk-nav-wrapper-selftest/4'
  generated_at = (Get-Date).ToUniversalTime().ToString('o')
  wrapper = $WrapperPath
  out_dir = $TestOut
  cases = @($results)
  passed = $passed
  failed = $failed
  all_ok = ($failed -eq 0)
}
[System.IO.File]::WriteAllText((Join-Path $TestOut 'wrapper-selftest.json'),
  ($doc | ConvertTo-Json -Depth 8), [System.Text.UTF8Encoding]::new($false))
Write-Output ("selftest passed={0} failed={1}" -f $passed, $failed)
if ($failed -ne 0) { exit 1 }
exit 0

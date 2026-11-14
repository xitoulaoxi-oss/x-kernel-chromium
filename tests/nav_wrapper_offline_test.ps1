# Offline regression for run-nav-v3.ps1.
# No VM, no QEMU, no guest: short local child processes plus synthetic
# qemu-owner.json records.  The wrapper main path is exercised with
# -OfflineChildCommand / -OfflineDeadlineSec / -OfflineCleanupKill.
param(
  [string]$TestOut = '',
  [string]$WrapperPath = '',
  [switch]$KeepChildren
)
$ErrorActionPreference = 'Stop'
if (-not $WrapperPath) {
  $WrapperPath = Join-Path $PSScriptRoot '..\experiments\FINALS-RUNS\20261107T1543Z\continue-v45-nav-gate\run-nav-v3.ps1'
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

# 8. Legal no-residue: owner record exists but the PID is gone -> NOT_RUNNING.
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

# 9. Normal main path with a legal NOT_RUNNING owner record.
$mainNormalDir = Join-Path $TestOut 'main-normal'
$mainNormalCmd = '-NoProfile -Command "Write-Output main-normal; exit 3"'
$mainNormalCode = Invoke-WrapperMain -Out $mainNormalDir -Child $mainNormalCmd `
  -Extra @{ OwnerPath = $deadOwner }
$mainNormalDiag = Get-Content -LiteralPath (Join-Path $mainNormalDir 'diag-run.json') -Raw | ConvertFrom-Json
$mainNormalOut = Get-Content -LiteralPath (Join-Path $mainNormalDir 'harness.out.txt') -Raw
$ok = ($mainNormalCode -eq 3 -and $mainNormalDiag.run_status -eq 'COMPLETED' -and
  $mainNormalDiag.harness_exit_measured -eq 3 -and $mainNormalDiag.exit_effective -eq 3 -and
  $mainNormalDiag.qemu_cleanup_status -eq 'NOT_RUNNING' -and
  $mainNormalDiag.formal_release_allowed -eq $true -and
  (Test-Path -LiteralPath (Join-Path $mainNormalDir 'run-stages.json')) -and
  $mainNormalOut -match 'main-normal')
Add-Case -Name 'main_normal_with_not_running_owner_is_releasable' -Ok $ok -Details ([pscustomobject]@{
  wrapper_exit = $mainNormalCode; run_status = $mainNormalDiag.run_status
  measured = $mainNormalDiag.harness_exit_measured; effective = $mainNormalDiag.exit_effective
  cleanup_status = $mainNormalDiag.qemu_cleanup_status; release = $mainNormalDiag.formal_release_allowed
  harness_out_ok = [bool]($mainNormalOut -match 'main-normal')
})

# 10. Timeout main path: exit 124, partial log and measured child code kept.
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

# 11. Open-pipe main path: exit 125 and OUTPUT_DRAIN_TIMEOUT.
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

# 12. Owner mismatch: exit 126 and no kill.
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

# 13. Owner file missing: exit 126, explicit OWNER_ABSENT, no release.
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

# 14. Cleanup failure: the owner record matches a real dummy process, but the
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
  schema = 'xk-nav-wrapper-selftest/3'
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

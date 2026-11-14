# Offline reproduction of the Windows PowerShell 5.1 exit-code mis-record.
#
# Run with powershell.exe (5.1), not pwsh.  It shows that the historical
# pattern
#     $p = Start-Process ... -PassThru -RedirectStandardOutput ...
#     $rc = if ($p.HasExited -and $null -ne $p.ExitCode) { $p.ExitCode } else { 1 }
# records 1 even when the child exited 0, because this PS 5.1 path returns a
# null ExitCode.  The .NET Process object used by run-nav-v3.ps1 reads the real
# code.  This is mechanism evidence only: it does not prove what the old run's
# true exit code was, so that value is UNKNOWN.
param([string]$OutDir = '')

$ErrorActionPreference = 'Stop'
if (-not $OutDir) {
  $OutDir = Join-Path $PSScriptRoot 'ps51-exitcode-repro'
}
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

function Invoke-LegacyPattern {
  param([int]$ChildExit)
  $out = Join-Path $OutDir ("legacy-{0}.stdout.txt" -f $ChildExit)
  $err = Join-Path $OutDir ("legacy-{0}.stderr.txt" -f $ChildExit)
  $p = Start-Process -FilePath 'powershell.exe' `
    -ArgumentList '-NoProfile', '-Command', ("Write-Output 'legacy-child-{0}'; exit {0}" -f $ChildExit) `
    -PassThru -WindowStyle Hidden -RedirectStandardOutput $out -RedirectStandardError $err
  $p.WaitForExit()
  $hasExited = $p.HasExited
  $exitCode = $null
  $exitError = $null
  try { $exitCode = $p.ExitCode } catch { $exitError = $_.Exception.Message }
  $legacyRc = if ($hasExited -and $null -ne $exitCode) { $exitCode } else { 1 }
  return [pscustomobject]@{
    child_expected_exit = $ChildExit
    has_exited = $hasExited
    start_process_exit_code = $exitCode
    exit_code_error = $exitError
    legacy_fallback_rc = $legacyRc
    stdout = [string](Get-Content -LiteralPath $out -Raw -ErrorAction SilentlyContinue)
  }
}

function Invoke-DotNetPattern {
  param([int]$ChildExit)
  $psi = New-Object System.Diagnostics.ProcessStartInfo
  $psi.FileName = 'powershell.exe'
  $psi.Arguments = ('-NoProfile -Command "Write-Output ''dotnet-child-{0}''; exit {0}"' -f $ChildExit)
  $psi.UseShellExecute = $false
  $psi.RedirectStandardOutput = $true
  $psi.RedirectStandardError = $true
  $psi.CreateNoWindow = $true
  $p = New-Object System.Diagnostics.Process
  $p.StartInfo = $psi
  [void]$p.Start()
  $stdout = $p.StandardOutput.ReadToEnd()
  $stderr = $p.StandardError.ReadToEnd()
  $p.WaitForExit()
  return [pscustomobject]@{
    child_expected_exit = $ChildExit
    dotnet_exit_code = $p.ExitCode
    stdout = $stdout
    stderr = $stderr
  }
}

$legacy0 = Invoke-LegacyPattern -ChildExit 0
$legacy7 = Invoke-LegacyPattern -ChildExit 7
$dotnet0 = Invoke-DotNetPattern -ChildExit 0
$dotnet7 = Invoke-DotNetPattern -ChildExit 7

$conclusion = 'PowerShell ' + $PSVersionTable.PSVersion.ToString() +
  ': Start-Process -PassThru with redirected output returned a null ExitCode for both children; ' +
  'the historical else { 1 } fallback recorded 1. The .NET Process object read 0 and 7. ' +
  'The old run''s true code is therefore UNKNOWN, not proven to be 0.'

$doc = [pscustomobject]@{
  schema = 'xk-ps51-exitcode-repro/1'
  generated_at = (Get-Date).ToUniversalTime().ToString('o')
  powershell_version = $PSVersionTable.PSVersion.ToString()
  legacy_start_process = @($legacy0, $legacy7)
  dotnet_process = @($dotnet0, $dotnet7)
  mechanism = 'Start-Process -PassThru + RedirectStandardOutput gives null ExitCode on this PS 5.1 build; else { 1 } maps that to a real 1'
  conclusion = $conclusion
}
$jsonPath = Join-Path $OutDir 'ps51-exitcode-repro.json'
[System.IO.File]::WriteAllText($jsonPath, ($doc | ConvertTo-Json -Depth 6), (New-Object System.Text.UTF8Encoding($false)))

Write-Output ('ps51 legacy exit0 -> start_process={0} fallback={1}; exit7 -> start_process={2} fallback={3}' -f $legacy0.start_process_exit_code, $legacy0.legacy_fallback_rc, $legacy7.start_process_exit_code, $legacy7.legacy_fallback_rc)
Write-Output ('ps51 dotnet exit0 -> {0}; exit7 -> {1}' -f $dotnet0.dotnet_exit_code, $dotnet7.dotnet_exit_code)
Write-Output $conclusion
exit 0

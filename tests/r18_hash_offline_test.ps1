# Offline regression for the round-18 host hash fix.
#
# The production failure (round 17) was: the v5 supervisor starts Windows
# PowerShell 5.1 through .NET ProcessStartInfo, the child inherits PowerShell
# 7's PSModulePath, Get-FileHash is not exported there, and the whole evidence
# write exits 1.  This test launches the *same shape* of child (PSModulePath
# prefixed with the PS7/codex module roots) and exercises the real
# host/command-result.ps1 + host/diagnostic-sequence.ps1 code paths.
#
# Checks inside the broken child:
#   1. Get-FileHash really is unavailable (otherwise the test is not testing);
#   2. core probe first, optional missing frame afterwards, page-check survives
#      and its recorded sha256 equals an independent byte-wise implementation;
#   3. a core-probe failure blocks the optional phase and keeps the failure doc;
#   4. a missing page-check file is reported as null, not invented;
#   5. streaming hash equals the independent implementation on empty/binary/UTF8
#      vectors.
# The parent then re-hashes the surviving evidence with native Get-FileHash and
# compares it with the child's digest (two hosts, two implementations).
param(
    [Parameter(Mandatory=$true)][string]$Out,
    [string]$Repo = ''
)
$ErrorActionPreference = 'Stop'
if (-not $Repo) { $Repo = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..')) }
New-Item -ItemType Directory -Force -Path $Out | Out-Null
$utf8 = [System.Text.UTF8Encoding]::new($false)

$childText = @'
$ErrorActionPreference = 'Stop'
. '__REPO__\host\command-result.ps1'
. '__REPO__\host\diagnostic-sequence.ps1'
$root = '__ROOT__'
$utf8 = [System.Text.UTF8Encoding]::new($false)
$results = New-Object System.Collections.ArrayList
function Add-Result([string]$name, [bool]$ok, $detail) {
    [void]$results.Add([pscustomobject]@{ name = $name; ok = $ok; detail = $detail })
}
function Get-IndependentSha256([string]$p) {
    $bytes = [System.IO.File]::ReadAllBytes($p)
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try { $hex = [BitConverter]::ToString($sha.ComputeHash($bytes)) } finally { $sha.Dispose() }
    return ($hex -replace '-', '').ToLowerInvariant()
}
$modulePath = $env:PSModulePath
$hasGfh = [bool](Get-Command Get-FileHash -ErrorAction SilentlyContinue)
Add-Result 'child_runs_without_getfilehash' (-not $hasGfh) ([pscustomobject]@{
    ps = $PSVersionTable.PSVersion.ToString(); module_path = $modulePath; getfilehash_present = $hasGfh })

# 1. Core probe first; the optional tail reports a missing completion frame.
$s1 = Join-Path $root 's1'
New-Item -ItemType Directory -Force -Path $s1 | Out-Null
$pageCheckText = '{"ok":true,"url":"file:///usr/share/kiosk/official/index.html","recovery":{"status":"PASS"},"identity_verdict":"SAME"}'
$s1Core = {
    [System.IO.File]::WriteAllText((Join-Path $s1 'page-check.json'), $pageCheckText, $utf8)
    [System.IO.File]::WriteAllText((Join-Path $s1 'navigation-result.json'), '{"ok":true,"outcome":"CONTENT_PRESENT"}', $utf8)
    return [pscustomobject]@{ ok = $true }
}.GetNewClosure()
$s1Optional = {
    param($t, $timeout)
    if ($t -match 'tail') {
        return [pscustomobject]@{ status = 'missing'; rc = $null; raw = '__xk_rc=$?; echo _kylin-x:~# _XK4818959__rc=$__xk_rc' + [char]10 }
    }
    return [pscustomobject]@{ status = 'ok'; rc = 0; raw = '__XK0000000__rc=0' + [char]10 }
}.GetNewClosure()
$s1r = Invoke-PostBootDiagnosticSequence -CoreProbe $s1Core -OptionalCommands @(
    'sh /tmp/xk-c1-perf-harvest.sh', 'tail -n 25 /tmp/perf.log', 'sh /tmp/xk-browser-identity-dump.sh') -InvokeOptionalCommand $s1Optional -OptionalDeadlineSec 20 -OutDir $s1
$s1doc = Get-Content -LiteralPath (Join-Path $s1 'diagnostic-phase-order.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$s1sha = Get-IndependentSha256 (Join-Path $s1 'page-check.json')
$s1tail = Join-Path $s1 'optional-failure-tail.txt'
$s1opt = Get-Content -LiteralPath (Join-Path $s1 'optional-phase.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$s1tailOk = (Test-Path -LiteralPath $s1tail) -and ((Get-IndependentSha256 $s1tail) -eq $s1opt.failure.tail_sha256)
Add-Result 'core_first_optional_missing_frame_keeps_evidence' ([bool](
    $s1doc.status -eq 'CORE_OK_OPTIONAL_FAILED' -and
    $s1doc.core.page_check.sha256 -eq $s1sha -and
    (Test-Path -LiteralPath (Join-Path $s1 'page-check.json')) -and
    $s1doc.order[0] -eq 'core-page-probe' -and $s1doc.order[1] -eq 'optional-serial' -and
    $s1r.optional.status -eq 'FAILED' -and $s1tailOk)) ([pscustomobject]@{
    status = $s1doc.status; doc_sha = $s1doc.core.page_check.sha256; independent_sha = $s1sha
    order = @($s1doc.order); tail_ok = $s1tailOk })

# 2. A core-probe failure is required: optional work never starts.
$s2 = Join-Path $root 's2'
New-Item -ItemType Directory -Force -Path $s2 | Out-Null
$s2Core = {
    [System.IO.File]::WriteAllText((Join-Path $s2 'page-check.json'), '{"ok":false}', $utf8)
    throw 'simulated core page-check failure'
}.GetNewClosure()
$s2Optional = {
    param($t, $timeout)
    Add-Content -LiteralPath (Join-Path $s2 'optional-called.log') -Value $t
    return [pscustomobject]@{ status = 'ok'; rc = 0; raw = '' }
}.GetNewClosure()
$s2Threw = $false
try {
    Invoke-PostBootDiagnosticSequence -CoreProbe $s2Core -OptionalCommands @('tail -n 2 /tmp/perf.log') -InvokeOptionalCommand $s2Optional -OptionalDeadlineSec 10 -OutDir $s2 | Out-Null
} catch { $s2Threw = $true }
$s2doc = Get-Content -LiteralPath (Join-Path $s2 'diagnostic-phase-order.json') -Raw -Encoding UTF8 | ConvertFrom-Json
Add-Result 'core_failure_blocks_optional_phase' ([bool](
    $s2Threw -and
    -not (Test-Path -LiteralPath (Join-Path $s2 'optional-called.log')) -and
    -not (Test-Path -LiteralPath (Join-Path $s2 'optional-phase.json')) -and
    $s2doc.status -eq 'CORE_FAILED' -and $s2doc.optional_status -eq 'NOT_RUN' -and
    (Test-Path -LiteralPath (Join-Path $s2 'page-check.json')))) ([pscustomobject]@{
    threw = $s2Threw; status = $s2doc.status; optional_status = $s2doc.optional_status })

# 3. Missing core evidence must be recorded as null, not fabricated.
$s3 = Join-Path $root 's3'
New-Item -ItemType Directory -Force -Path $s3 | Out-Null
$s3Core = { return [pscustomobject]@{ ok = $true } }.GetNewClosure()
$s3Optional = { param($t, $timeout) return [pscustomobject]@{ status = 'ok'; rc = 0; raw = '__XK0000001__rc=0' + [char]10 } }.GetNewClosure()
$s3r = Invoke-PostBootDiagnosticSequence -CoreProbe $s3Core -OptionalCommands @('true') -InvokeOptionalCommand $s3Optional -OptionalDeadlineSec 10 -OutDir $s3
$s3doc = Get-Content -LiteralPath (Join-Path $s3 'diagnostic-phase-order.json') -Raw -Encoding UTF8 | ConvertFrom-Json
Add-Result 'missing_page_check_is_null_not_invented' ([bool](
    $null -eq $s3doc.core.page_check -and $s3doc.core.navigation_result -eq $null -and
    $s3doc.status -eq 'CORE_AND_OPTIONAL_COMPLETE')) ([pscustomobject]@{
    status = $s3doc.status; page_check = $s3doc.core.page_check })

# 4. Streaming digest equals a byte-wise independent implementation.
$vdir = Join-Path $root 'vectors'
New-Item -ItemType Directory -Force -Path $vdir | Out-Null
$empty = Join-Path $vdir 'empty.bin'
[System.IO.File]::WriteAllBytes($empty, (New-Object byte[] 0))
$binary = Join-Path $vdir 'binary.bin'
$bytes = New-Object byte[] 4096
for ($i = 0; $i -lt $bytes.Length; $i++) { $bytes[$i] = [byte](($i * 37 + 11) % 251) }
[System.IO.File]::WriteAllBytes($binary, $bytes)
$text = Join-Path $vdir 'text-utf8-crlf.txt'
# Built from code points so this test file itself stays ASCII (5.1 reads BOM-less files as ANSI).
$cjk = [string]([char]0x7B2C + [char]0x4E00 + [char]0x884C)
[System.IO.File]::WriteAllText($text, ($cjk + [char]13 + [char]10 + 'second' + [char]13 + [char]10 + 'x-kernel finals'), $utf8)
$vectorOk = $true
$vectorDetail = @()
foreach ($f in @($empty, $binary, $text)) {
    $a = Get-FileSha256 -Path $f
    $b = Get-IndependentSha256 $f
    $ok = ($a -eq $b -and $a -match '^[0-9a-f]{64}$')
    if (-not $ok) { $vectorOk = $false }
    $vectorDetail += [pscustomobject]@{ file = $f; bytes = (Get-Item -LiteralPath $f).Length; stream = $a; independent = $b; ok = $ok }
}
Add-Result 'stream_hash_equals_independent_bytewise' ([bool]$vectorOk) ([pscustomobject]@{ vectors = $vectorDetail })

$doc = [pscustomobject]@{
    schema = 'xk-r18-hash-offline-child/1'
    generated_utc = (Get-Date).ToUniversalTime().ToString('o')
    ps = $PSVersionTable.PSVersion.ToString()
    module_path = $modulePath
    results = @($results)
    passed = @($results | Where-Object { $_.ok }).Count
    failed = @($results | Where-Object { -not $_.ok }).Count
}
[System.IO.File]::WriteAllText((Join-Path $root 'child-results.json'), ($doc | ConvertTo-Json -Depth 8), $utf8)
if ($doc.failed -ne 0) { exit 1 }
exit 0
'@

function Invoke-BrokenChild([string]$Root, [string]$ModulePath) {
    New-Item -ItemType Directory -Force -Path $Root | Out-Null
    $scriptPath = Join-Path $Root 'r18-hash-child.ps1'
    $body = $childText.Replace('__REPO__', $Repo).Replace('__ROOT__', $Root)
    # Windows PowerShell 5.1 reads a BOM-less .ps1 as ANSI; keep the UTF-8 vector literal intact.
    [System.IO.File]::WriteAllText($scriptPath, $body, [System.Text.UTF8Encoding]::new($true))
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = 'powershell.exe'
    $psi.Arguments = '-NoProfile -ExecutionPolicy Bypass -File "' + $scriptPath + '"'
    $psi.UseShellExecute = $false
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.CreateNoWindow = $true
    $psi.EnvironmentVariables['PSModulePath'] = $ModulePath
    $proc = [System.Diagnostics.Process]::Start($psi)
    $stdout = $proc.StandardOutput.ReadToEnd()
    $stderr = $proc.StandardError.ReadToEnd()
    $proc.WaitForExit()
    return [pscustomobject]@{ exit_code = $proc.ExitCode; stdout = $stdout; stderr = $stderr; root = $Root; script = $scriptPath }
}

$nativePath = [Environment]::GetEnvironmentVariable('PSModulePath','Machine') + ';' + [Environment]::GetEnvironmentVariable('PSModulePath','User')
$ps7Roots = @(
    'C:\Users\a\Documents\PowerShell\Modules',
    'C:\Program Files\PowerShell\Modules',
    'C:\Users\a\.cache\codex-runtimes\codex-primary-runtime\dependencies\native\powershell\Modules'
) -join ';'
$brokenPath = $ps7Roots + ';' + $nativePath

$broken = Invoke-BrokenChild -Root (Join-Path $Out 'broken') -ModulePath $brokenPath
$childDoc = $null
$resultPath = Join-Path $broken.root 'child-results.json'
if (Test-Path -LiteralPath $resultPath) { $childDoc = Get-Content -LiteralPath $resultPath -Raw -Encoding UTF8 | ConvertFrom-Json }

$pageCheckPath = Join-Path (Join-Path $broken.root 's1') 'page-check.json'
$parentHash = $null
if (Test-Path -LiteralPath $pageCheckPath) { $parentHash = (Get-FileHash -LiteralPath $pageCheckPath -Algorithm SHA256).Hash.ToLowerInvariant() }
$childHash = $null
if ($childDoc) {
    $case = @($childDoc.results | Where-Object { $_.name -eq 'core_first_optional_missing_frame_keeps_evidence' })[0]
    if ($case) { $childHash = $case.detail.doc_sha }
}
$envCase = $null
if ($childDoc) { $envCase = @($childDoc.results | Where-Object { $_.name -eq 'child_runs_without_getfilehash' })[0] }
$envIsBrokenShape = [bool]($envCase -and $envCase.ok -and $envCase.detail.module_path -match 'codex-runtimes')

$checks = [ordered]@{
    child_exit_zero = ($broken.exit_code -eq 0)
    child_all_cases_ok = [bool]($childDoc -and $childDoc.failed -eq 0 -and $childDoc.passed -ge 5)
    child_env_is_broken_shape = $envIsBrokenShape
    child_getfilehash_absent = [bool]($envCase -and $envCase.detail.getfilehash_present -eq $false)
    page_check_survived = (Test-Path -LiteralPath $pageCheckPath)
    cross_host_hash_matches = [bool]($parentHash -and $childHash -and $parentHash -eq $childHash)
}
$ok = $true
foreach ($k in $checks.Keys) { if (-not $checks[$k]) { $ok = $false } }

$verification = [pscustomobject]@{
    schema = 'xk-r18-hash-offline-verification/1'
    generated_utc = (Get-Date).ToUniversalTime().ToString('o')
    ok = $ok
    checks = [pscustomobject]$checks
    parent_native_sha256 = $parentHash
    child_doc_sha256 = $childHash
    child = $broken
    child_doc = $childDoc
    module_path_used = $brokenPath
}
[System.IO.File]::WriteAllText((Join-Path $Out 'hash-offline-verification.json'), ($verification | ConvertTo-Json -Depth 10), $utf8)
Write-Output ('hash-offline ok=' + $ok + ' child_exit=' + $broken.exit_code)
if ($childDoc) { Write-Output ('child passed=' + $childDoc.passed + ' failed=' + $childDoc.failed) }
if ($broken.stderr) { Write-Output ('child stderr: ' + $broken.stderr) }
if (-not $ok) { exit 1 }
exit 0

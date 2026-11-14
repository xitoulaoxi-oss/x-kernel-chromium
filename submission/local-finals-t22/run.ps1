# One-click clean staging verification.
$here = Split-Path -Parent $MyInvocation.MyCommand.Definition
Set-Location $here
$names = @('HTTPS_PROXY','https_proxy','HTTP_PROXY','http_proxy','ALL_PROXY','all_proxy','NO_PROXY','no_proxy')
foreach ($n in $names) { [System.Environment]::SetEnvironmentVariable($n, $null, 'Process') }
& python (Join-Path $here 'run_staging_wrapper.py')
$rc = $LASTEXITCODE
if ($rc -ne 0) { exit $rc }
& python (Join-Path $here 'final_acceptance_t22.py')
exit $LASTEXITCODE

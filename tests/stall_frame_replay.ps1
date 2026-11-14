# Replay the original v55 stall fragment through the unchanged frame parser.
#
# This is evidence-only: it reads the original harness.out.txt and
# tx-trace.jsonl, never sends a guest command and never invents an rc.  The
# fragment is the one logged before `tail -n 25 /tmp/perf.log`; the observed
# echo has a shell prompt inserted and loses the leading underscore of the
# nonce, so the full result token is absent.
param(
    [string]$Harness = 'experiments/FINALS-RUNS/20261108T2102Z/continue-v55-nav-fix-single-vm/vm/harness.out.txt',
    [string]$TxTrace = 'experiments/FINALS-RUNS/20261108T2102Z/continue-v55-nav-fix-single-vm/vm/tx-trace.jsonl',
    [string]$Nonce = 'XK4818959',
    [string]$Out = ''
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot '..\host\command-result.ps1')

$harnessPath = [System.IO.Path]::GetFullPath((Join-Path (Get-Location) $Harness))
$txPath = [System.IO.Path]::GetFullPath((Join-Path (Get-Location) $TxTrace))
if (-not (Test-Path -LiteralPath $harnessPath)) { throw "harness log missing: $harnessPath" }
if (-not (Test-Path -LiteralPath $txPath)) { throw "tx trace missing: $txPath" }

$text = [System.IO.File]::ReadAllText($harnessPath, [System.Text.Encoding]::UTF8)
$commandHeader = '=== guest cmd: tail -n 25 /tmp/perf.log ==='
$start = $text.IndexOf($commandHeader)
if ($start -lt 0) { throw 'stall command header not found' }
$fragment = $text.Substring($start)
$lines = $fragment -split "`n"

$txAll = @(Get-Content -LiteralPath $txPath | ForEach-Object { $_ | ConvertFrom-Json })
$txForNonce = @($txAll | Where-Object { $_.direction -eq 'tx' -and $_.nonce -eq $Nonce })
$rxForNonce = @($txAll | Where-Object { $_.direction -eq 'rx' -and $_.nonce -eq $Nonce })
$tx = if ($txForNonce.Count -gt 0) { $txForNonce[0] } else { $null }
$streaming = Get-GuestCommandResultDetail -Transcript $fragment -Nonce $Nonce
$atEnd = Get-GuestCommandResultDetail -Transcript $fragment -Nonce $Nonce -AtEnd
$fullToken = '__' + $Nonce + '__rc='
$truncatedToken = '_' + $Nonce + '__rc='
$echoLine = @($lines | Where-Object { $_.IndexOf($Nonce) -ge 0 })[0]
$promptInterleaved = [bool]($echoLine -and $echoLine -match 'echo\s+_kylin-x:~\#\s+_' + [regex]::Escape($Nonce))
$hasFullToken = [bool]$fragment.Contains($fullToken)
$hasTruncatedToken = [bool]($fragment.Contains($truncatedToken) -and -not $hasFullToken)
$tailOutputPresent = [bool]($fragment -match 'handshake failed|CreatePlatformSocket\(\) failed')
$classification = Get-SerialFailureClass -Status $atEnd.status -Rc $atEnd.rc

$nonceReuse = @($txAll | Where-Object { $_.direction -eq 'tx' -and $_.nonce -eq $Nonce }).Count
$sameSeqAfter = @($txAll | Where-Object { $_.direction -eq 'tx' -and $_.seq -eq $tx.seq -and $_.at_utc -gt $tx.at_utc }).Count

if ($atEnd.status -eq 'ok') { throw 'FAIL: stalled fragment parsed as success' }
if ($null -ne $atEnd.rc) { throw 'FAIL: a return code was fabricated from an incomplete frame' }
if ($hasFullToken) { throw 'FAIL: the fragment contains a full completion token' }
if ($nonceReuse -ne 1) { throw "FAIL: nonce was sent $nonceReuse times" }
if ($rxForNonce.Count -ne 0) { throw 'FAIL: an rx frame exists for the stalled nonce' }

$doc = [pscustomobject]@{
    schema = 'xk-v55-stall-replay/1'
    generated_utc = (Get-Date).ToUniversalTime().ToString('o')
    source = [pscustomobject]@{
        harness = [pscustomobject]@{ path = $Harness; bytes = (Get-Item -LiteralPath $harnessPath).Length; sha256 = (Get-FileHash -LiteralPath $harnessPath -Algorithm SHA256).Hash.ToLowerInvariant() }
        tx_trace = [pscustomobject]@{ path = $TxTrace; bytes = (Get-Item -LiteralPath $txPath).Length; sha256 = (Get-FileHash -LiteralPath $txPath -Algorithm SHA256).Hash.ToLowerInvariant() }
        command = 'tail -n 25 /tmp/perf.log'
        nonce = $Nonce
    }
    tx = [pscustomobject]@{
        present = [bool]$tx
        seq = $(if ($tx) { $tx.seq } else { $null })
        at_utc = $(if ($tx) { $tx.at_utc } else { $null })
        marker_contains_full_token = [bool]($tx -and $tx.marker -and $tx.marker.Contains($fullToken))
        sends_with_this_nonce = $nonceReuse
        resend_after_tx = $sameSeqAfter
    }
    rx = [pscustomobject]@{
        present = [bool]($rxForNonce.Count -gt 0)
        count = $rxForNonce.Count
    }
    fragment = [pscustomobject]@{
        full_token_present = $hasFullToken
        truncated_nonce_echo_present = $hasTruncatedToken
        prompt_inserted_into_echo = $promptInterleaved
        perf_log_output_present = $tailOutputPresent
        echo_excerpt = $(if ($echoLine) { $echoLine.Trim() } else { $null })
        parser_streaming_status = $streaming.status
        parser_at_end_status = $atEnd.status
        parser_rc = $atEnd.rc
        classification = $classification
        complete_result_frames = $atEnd.frames
    }
    verdict = [pscustomobject]@{
        frame_accepted_as_success = [bool]($atEnd.status -eq 'ok')
        rc_fabricated = [bool]($null -ne $atEnd.rc)
        command_execution = 'UNPROVEN (tail output is consistent with execution, but no completion frame exists)'
        layer = 'serial echo interleaving; full nonce lost in the echoed command; host frame parser reports missing'
        resend_attempted = $false
        action_taken_after_stall = 'none; wrapper deadline killed the child, QEMU cleanup recorded separately'
    }
}
$json = $doc | ConvertTo-Json -Depth 8
if ($Out) {
    [System.IO.File]::WriteAllText([System.IO.Path]::GetFullPath((Join-Path (Get-Location) $Out)), $json, [System.Text.UTF8Encoding]::new($false))
} else {
    Write-Output $json
}

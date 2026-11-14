# Serial transport guard: a reset/EOF marks the stream invalid once and keeps
# the first error; later calls must never surface a raw GetStream failure.
function New-SerialState {
    return [pscustomobject]@{ dead = $false; firstError = $null; stage = $null }
}
function Set-SerialDead {
    param($State, $ErrorText, [string]$Stage)
    if (-not $State.dead) {
        $State.dead = $true
        $State.firstError = "$ErrorText"
        $State.stage = $Stage
    }
}
function Test-SerialAlive {
    param($Client, $State)
    if (-not $Client -or -not $Client.Connected) { Set-SerialDead -State $State -ErrorText 'socket not connected' -Stage 'poll'; return $false }
    try {
        if ($Client.Client.Poll(0, [Net.Sockets.SelectMode]::SelectRead)) {
            $buf = New-Object byte[] 1
            $n = $Client.Client.Receive($buf, 0, 1, [Net.Sockets.SocketFlags]::Peek)
            if ($n -eq 0) { Set-SerialDead -State $State -ErrorText 'peer EOF (recv 0)' -Stage 'poll'; return $false }
        }
        return $true
    } catch {
        Set-SerialDead -State $State -ErrorText $_ -Stage 'poll'
        return $false
    }
}
function Get-SerialStream {
    param($Client, $State, [string]$Stage = 'serial')
    if ($State.dead) { throw "SERIAL_TRANSPORT_FAILED: stream already invalid (first: $($State.firstError))" }
    try {
        if (-not (Test-SerialAlive -Client $Client -State $State)) { throw "serial peer invalid: $($State.firstError)" }
        return $Client.GetStream()
    } catch {
        Set-SerialDead -State $State -ErrorText $_ -Stage $Stage
        throw "SERIAL_TRANSPORT_FAILED: $_"
    }
}
function Write-SerialBytes {
    param($Client, [byte[]]$Bytes, $State)
    try {
        $s = Get-SerialStream -Client $Client -State $State -Stage 'write'
        $s.Write($Bytes, 0, $Bytes.Length)
        $s.Flush()
    } catch {
        Set-SerialDead -State $State -ErrorText $_ -Stage 'write'
        throw
    }
}

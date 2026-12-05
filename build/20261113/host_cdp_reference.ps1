param(
  [Parameter(Mandatory=$true)][int]$Port,
  [Parameter(Mandatory=$true)][string]$Out
)
# Independent reference client: .NET ClientWebSocket, not the guest C code.
$ErrorActionPreference = 'Stop'
$log = [ordered]@{ schema='xk-20261113-host-reference/1'; port=$Port; steps=@() }
function Step($name, $data) {
  $log.steps += [ordered]@{ step=$name; t_ms=[math]::Round(((Get-Date).ToUniversalTime() -
      [datetime]'1970-01-01').TotalMilliseconds,1); data=$data }
}
try {
  $list = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/json/list" -TimeoutSec 10
  $page = @($list | Where-Object { $_.type -eq 'page' })[0]
  if (-not $page) { throw 'no page target' }
  Step 'list' ([ordered]@{ id=$page.id; url=$page.url; title=$page.title; ws=$page.webSocketDebuggerUrl })
  $ws = New-Object System.Net.WebSockets.ClientWebSocket
  $ct = [Threading.CancellationToken]::None
  $sw = [Diagnostics.Stopwatch]::StartNew()
  $ws.ConnectAsync([Uri]$page.webSocketDebuggerUrl, $ct).Wait(15000) | Out-Null
  Step 'ws_connect' ([ordered]@{ state="$($ws.State)"; ms=$sw.ElapsedMilliseconds })
  function Rpc([int]$id, [string]$method, $params) {
    $msg = @{ id=$id; method=$method }
    if ($null -ne $params) { $msg.params = $params }
    $json = $msg | ConvertTo-Json -Compress -Depth 8
    $bytes = [Text.Encoding]::UTF8.GetBytes($json)
    $seg = [ArraySegment[byte]]::new($bytes)
    $ws.SendAsync($seg, 'Text', $true, $ct).Wait(10000) | Out-Null
    $buf = New-Object byte[] 262144
    $deadline = (Get-Date).AddSeconds(15)
    while ((Get-Date) -lt $deadline) {
      $rseg = [ArraySegment[byte]]::new($buf)
      $task = $ws.ReceiveAsync($rseg, $ct)
      if (-not $task.Wait(15000)) { throw "recv timeout for $method" }
      $n = $task.Result.Count
      $txt = [Text.Encoding]::UTF8.GetString($buf, 0, $n)
      $obj = $txt | ConvertFrom-Json
      if ($obj.id -eq $id) { return $txt }
    }
    throw "no reply for $method"
  }
  Step 'page_enable' (Rpc 2 'Page.enable' $null)
  Step 'runtime_enable' (Rpc 3 'Runtime.enable' $null)
  Step 'frame_tree' (Rpc 4 'Page.getFrameTree' $null)
  $expr = "JSON.stringify({t:performance.timeOrigin,l:(performance.getEntriesByType('navigation')[0]||{}).loadEventEnd||0,n:document.readyState,p:((performance.getEntriesByType('paint').filter(function(e){return e.name==='first-contentful-paint'})[0]||{}).startTime)||0})"
  Step 'evaluate' (Rpc 5 'Runtime.evaluate' @{ expression=$expr; returnByValue=$true })
  $log.result = 'HOST_REFERENCE_READY'
} catch {
  $log.result = 'HOST_REFERENCE_FAILED'
  $log.error = "$_"
} finally {
  try { if ($ws) { $ws.Dispose() } } catch {}
  ($log | ConvertTo-Json -Depth 10) | Set-Content -Path $Out -Encoding UTF8
  Write-Output $log.result
}

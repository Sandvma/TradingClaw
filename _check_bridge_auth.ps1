$ErrorActionPreference='Stop'
. "C:\Users\svmal\clawd\mt5_env.ps1"
if([string]::IsNullOrWhiteSpace($env:MT5_BRIDGE_TOKEN)){
  Write-Output "NO_TOKEN_IN_ENV_AFTER_LOADING_mt5_env.ps1"
  exit 2
}
$token = $env:MT5_BRIDGE_TOKEN
$headers = @{ Authorization = "Bearer $token" }
$urls = @(
  'http://127.0.0.1:8787/status',
  'http://127.0.0.1:8787/positions',
  'http://127.0.0.1:8787/journal'
)
foreach($u in $urls){
  try{
    $r = Invoke-WebRequest -UseBasicParsing -Headers $headers -Uri $u -TimeoutSec 10
    Write-Output ("OK {0} -> {1} {2}" -f $u,$r.StatusCode,$r.StatusDescription)
    if($r.Content){
      $c=$r.Content
      if($c.Length -gt 1200){$c=$c.Substring(0,1200)+'...'}
      Write-Output $c
    }
  } catch {
    $msg=$_.Exception.Message
    $code=''
    try{ if($_.Exception.Response){ $code = $_.Exception.Response.StatusCode.value__ } } catch {}
    Write-Output ("ERR {0} -> {1} {2}" -f $u,$code,$msg)
  }
  Write-Output '---'
}

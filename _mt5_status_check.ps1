param([string]$Token)
try {
  $r = Invoke-RestMethod -Uri 'http://127.0.0.1:8787/status' -Headers @{ Authorization = ('Bearer ' + $Token) } -TimeoutSec 5
  $r | ConvertTo-Json -Depth 10
} catch {
  'ERROR'
}

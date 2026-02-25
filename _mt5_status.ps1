$ProgressPreference='SilentlyContinue'
try {
  $t = (Get-Content -Raw 'C:\Users\svmal\clawd\mt5_bridge_token.txt').Trim()
  $r = Invoke-RestMethod -Uri 'http://127.0.0.1:8787/status' -Headers @{ Authorization = ('Bearer ' + $t) } -TimeoutSec 5
  $r | ConvertTo-Json -Compress
} catch {
  'OFFLINE'
}

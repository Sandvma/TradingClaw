Set-StrictMode -Version Latest
$ErrorActionPreference='SilentlyContinue'
Set-Location 'C:\Users\svmal\clawd'

$symbols = @('EURUSD','GBPUSD','USDJPY','USDCAD','USDCHF','AUDUSD','NZDUSD','XAUUSD','XAGUSD','XTIUSD','XBRUSD','US30','US500','USTEC','BTCUSD')
foreach ($s in $symbols) {
  & 'C:\Python313\python.exe' 'C:\Users\svmal\clawd\mt5_manual_symbol_kill.py' unkill $s
}

# Restart bridge so it reloads state from disk
Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -match 'mt5_bridge\.py' } | ForEach-Object {
  try { Stop-Process -Id $_.ProcessId -Force } catch {}
}
Start-Process -FilePath 'powershell.exe' -WindowStyle Hidden -ArgumentList @('-NoProfile','-ExecutionPolicy','Bypass','-File','C:\Users\svmal\clawd\start_mt5_bridge.ps1')

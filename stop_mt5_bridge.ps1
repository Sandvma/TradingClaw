Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

# Best-effort stop: kill python processes that are running mt5_bridge.py
Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object {
  $_.CommandLine -match "mt5_bridge\.py"
} | ForEach-Object {
  Write-Output ("Stopping PID {0}" -f $_.ProcessId)
  Stop-Process -Id $_.ProcessId -Force
}

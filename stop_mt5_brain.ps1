Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

# Kill python processes running mt5_brain.py
Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object {
  $_.CommandLine -match "mt5_brain\.py"
} | ForEach-Object {
  Write-Output ("Stopping PID {0}" -f $_.ProcessId)
  Stop-Process -Id $_.ProcessId -Force
}

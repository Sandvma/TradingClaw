Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object {
  $_.CommandLine -match "mt5_position_manager\.py"
} | ForEach-Object {
  Write-Output ("Stopping PID {0}" -f $_.ProcessId)
  Stop-Process -Id $_.ProcessId -Force
}

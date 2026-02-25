Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

# Checks whether mt5_brain.py is running (python.exe process whose CommandLine contains mt5_brain.py)
# Output:
#  - RUNNING pid=<pid>
#  - NOT_RUNNING

$procs = Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
  Where-Object { $_.CommandLine -and ($_.CommandLine -match [regex]::Escape('mt5_brain.py')) }

$procsArr = @($procs)
if ($procsArr.Count -gt 0) {
  $pids = ($procsArr | Select-Object -ExpandProperty ProcessId)
  Write-Output ("RUNNING pid=" + ($pids -join ','))
  exit 0
}

Write-Output "NOT_RUNNING"
exit 1

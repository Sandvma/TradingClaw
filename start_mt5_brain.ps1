Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

. "$PSScriptRoot\mt5_env.ps1"

$logs = Join-Path $PSScriptRoot "logs"
New-Item -ItemType Directory -Force -Path $logs | Out-Null

$logFile = Join-Path $logs ("mt5_brain_" + (Get-Date -Format "yyyy-MM-dd") + ".log")

$cmd = "cmd.exe"
$py = "C:\Python313\python.exe"
$args = @("/c", "`"$py`" -u `"$PSScriptRoot\mt5_brain.py`" >> `"$logFile`" 2>>&1")

Start-Process -FilePath $cmd -ArgumentList $args -WorkingDirectory $PSScriptRoot -WindowStyle Hidden

Start-Sleep -Seconds 2
$check = Join-Path $PSScriptRoot "mt5_check_brain.ps1"
if (Test-Path $check) {
  & $check
}

Write-Output "Started mt5_brain.py (logging to $logFile)"

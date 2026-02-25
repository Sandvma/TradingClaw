Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

. "$PSScriptRoot\mt5_env.ps1"

$logs = Join-Path $PSScriptRoot "logs"
New-Item -ItemType Directory -Force -Path $logs | Out-Null

$logFile = Join-Path $logs ("mt5_position_manager_" + (Get-Date -Format "yyyy-MM-dd") + ".log")
$logErr  = Join-Path $logs ("mt5_position_manager_" + (Get-Date -Format "yyyy-MM-dd") + ".err.log")

$py = "C:\Python313\python.exe"
$script = Join-Path $PSScriptRoot "mt5_position_manager.py"

Start-Process -FilePath $py `
  -ArgumentList @("-u", $script) `
  -WorkingDirectory $PSScriptRoot `
  -WindowStyle Hidden `
  -RedirectStandardOutput $logFile `
  -RedirectStandardError $logErr

Write-Output "Started mt5_position_manager.py (logging to $logFile)"

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

. "$PSScriptRoot\mt5_env.ps1"

$logs = Join-Path $PSScriptRoot "logs"
New-Item -ItemType Directory -Force -Path $logs | Out-Null

$logOut = Join-Path $logs ("mt5_bridge_" + (Get-Date -Format "yyyy-MM-dd") + ".log")
$logErr = Join-Path $logs ("mt5_bridge_" + (Get-Date -Format "yyyy-MM-dd") + ".err.log")

$py = "C:\Python313\python.exe"

Start-Process -FilePath $py `
  -ArgumentList @("-u", "$PSScriptRoot\mt5_bridge.py") `
  -WorkingDirectory $PSScriptRoot `
  -WindowStyle Hidden `
  -RedirectStandardOutput $logOut `
  -RedirectStandardError $logErr

Start-Sleep -Seconds 2
Write-Output "Started mt5_bridge.py (logging to $logOut / $logErr)"

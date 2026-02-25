Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

# Run this script from an elevated PowerShell (Run as Administrator).
# It will:
#  - Install NSSM services for MT5 bridge, brain, and position manager supervisors
#  - Configure logs + auto-start
#
# Prereq:
#  - Place nssm.exe at C:\nssm\nssm.exe (x64)

$nssm = 'C:\nssm\nssm.exe'
if (!(Test-Path $nssm)) {
  throw "nssm.exe not found at $nssm. Download NSSM (x64) and place it there."
}

$root = 'C:\Users\svmal\clawd'
if (!(Test-Path $root)) {
  throw "Workspace not found at $root"
}

$ps = "$env:WINDIR\System32\WindowsPowerShell\v1.0\powershell.exe"
$logs = Join-Path $root 'logs'
New-Item -ItemType Directory -Force -Path $logs | Out-Null

function Install-ServiceNSSM {
  param(
    [Parameter(Mandatory=$true)][string]$Name,
    [Parameter(Mandatory=$true)][string]$Script
  )

  $scriptPath = Join-Path $root $Script
  if (!(Test-Path $scriptPath)) {
    throw "Script not found: $scriptPath"
  }

  & $nssm install $Name $ps "-NoProfile -ExecutionPolicy Bypass -File `"$scriptPath`""
  & $nssm set $Name AppDirectory $root
  & $nssm set $Name Start SERVICE_AUTO_START

  $stdout = Join-Path $logs ("nssm_" + $Name + "_stdout.log")
  $stderr = Join-Path $logs ("nssm_" + $Name + "_stderr.log")
  & $nssm set $Name AppStdout $stdout
  & $nssm set $Name AppStderr $stderr
  & $nssm set $Name AppRotateFiles 1
  & $nssm set $Name AppRotateOnline 1

  Write-Output "INSTALLED $Name -> $scriptPath"
}

Install-ServiceNSSM -Name 'MT5BridgeSupervisor' -Script 'run_mt5_bridge_forever.ps1'
Install-ServiceNSSM -Name 'MT5BrainSupervisor' -Script 'run_mt5_brain_forever.ps1'
Install-ServiceNSSM -Name 'MT5PositionManagerSupervisor' -Script 'run_mt5_position_manager_forever.ps1'

Write-Output 'DONE. Next:'
Write-Output '  1) Open services.msc and set Log On for these services to your Windows user (recommended)'
Write-Output '  2) Start them:  net start MT5BridgeSupervisor; net start MT5BrainSupervisor; net start MT5PositionManagerSupervisor'

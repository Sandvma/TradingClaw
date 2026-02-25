Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$root = Split-Path -Parent $MyInvocation.MyCommand.Path

function Register-MT5Task {
  param(
    [Parameter(Mandatory=$true)][string]$Name,
    [Parameter(Mandatory=$true)][string]$ScriptPath
  )

  if (!(Test-Path $ScriptPath)) {
    throw "Script not found: $ScriptPath"
  }

  $action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$ScriptPath`""
  $trigger = New-ScheduledTaskTrigger -AtLogOn
  $principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -RunLevel Highest
  $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -MultipleInstances IgnoreNew

  $task = New-ScheduledTask -Action $action -Trigger $trigger -Principal $principal -Settings $settings

  Register-ScheduledTask -TaskName $Name -InputObject $task -Force | Out-Null
  Write-Output "REGISTERED $Name -> $ScriptPath"
}

Register-MT5Task -Name 'MT5 Bridge Supervisor' -ScriptPath (Join-Path $root 'run_mt5_bridge_forever.ps1')
Register-MT5Task -Name 'MT5 Brain Supervisor' -ScriptPath (Join-Path $root 'run_mt5_brain_forever.ps1')
Register-MT5Task -Name 'MT5 Position Manager Supervisor' -ScriptPath (Join-Path $root 'run_mt5_position_manager_forever.ps1')

Write-Output 'DONE'

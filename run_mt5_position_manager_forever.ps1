Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

. "$PSScriptRoot\mt5_env.ps1"

$logs = Join-Path $PSScriptRoot "logs"
New-Item -ItemType Directory -Force -Path $logs | Out-Null

# Use a unique log file per supervisor start to avoid file locks (e.g., tasks running as SYSTEM).
$logFile = Join-Path $logs ("mt5_position_manager_" + (Get-Date -Format "yyyy-MM-dd_HHmmss") + ".log")
$py = "C:\Python313\python.exe"
$script = Join-Path $PSScriptRoot "mt5_position_manager.py"

"[run_forever] starting supervisor at $(Get-Date -Format o)" | Out-File -FilePath $logFile -Append -Encoding utf8

while ($true) {
  try {
    "[run_forever] launching position manager at $(Get-Date -Format o)" | Out-File -FilePath $logFile -Append -Encoding utf8

    # Avoid PowerShell terminating on native STDERR output.
    $cmd = "cmd.exe"
    # Run via cmd.exe so redirections (>> and 2>>&1) work reliably.
    # Use PowerShell-escaped quotes (`") inside the cmd /c string.
    $args = @(
      "/c",
      "`"$py`" -u `"$script`" >> `"$logFile`" 2>>&1"
    )
    & $cmd @args

    "[run_forever] position manager exited (code=$LASTEXITCODE) at $(Get-Date -Format o)" | Out-File -FilePath $logFile -Append -Encoding utf8
  } catch {
    "[run_forever] error: $($_.Exception.Message) at $(Get-Date -Format o)" | Out-File -FilePath $logFile -Append -Encoding utf8
  }
  Start-Sleep -Seconds 5
}

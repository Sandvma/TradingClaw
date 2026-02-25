Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

. "$PSScriptRoot\mt5_env.ps1"

# Ensure SYSTEM (Task Scheduler) can import dependencies installed to workspace.
$deps = Join-Path $PSScriptRoot "pydeps"
if (Test-Path $deps) {
  if ($env:PYTHONPATH) {
    $env:PYTHONPATH = "$deps;$env:PYTHONPATH"
  } else {
    $env:PYTHONPATH = "$deps"
  }
}

$logs = Join-Path $PSScriptRoot "logs"
New-Item -ItemType Directory -Force -Path $logs | Out-Null

# Use a unique log file per supervisor start to avoid file locks (e.g., tasks running as SYSTEM).
$logFile = Join-Path $logs ("mt5_brain_" + (Get-Date -Format "yyyy-MM-dd_HHmmss") + ".log")
$py = "C:\Python313\python.exe"
$script = Join-Path $PSScriptRoot "mt5_brain.py"

"[run_forever] starting supervisor at $(Get-Date -Format o)" | Out-File -FilePath $logFile -Append -Encoding utf8

while ($true) {
  try {
    "[run_forever] launching brain at $(Get-Date -Format o)" | Out-File -FilePath $logFile -Append -Encoding utf8

    # Avoid PowerShell terminating on native STDERR output.
    $cmd = "cmd.exe"
    # Run via cmd.exe so redirections (>> and 2>>&1) work reliably.
    # Use PowerShell-escaped quotes (`") inside the cmd /c string.
    $args = @(
      "/c",
      "`"$py`" -u `"$script`" >> `"$logFile`" 2>>&1"
    )
    & $cmd @args

    "[run_forever] brain exited (code=$LASTEXITCODE) at $(Get-Date -Format o)" | Out-File -FilePath $logFile -Append -Encoding utf8
  } catch {
    "[run_forever] error: $($_.Exception.Message) at $(Get-Date -Format o)" | Out-File -FilePath $logFile -Append -Encoding utf8
  }
  Start-Sleep -Seconds 5
}

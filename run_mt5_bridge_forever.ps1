Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

. "$PSScriptRoot\mt5_env.ps1"

$logs = Join-Path $PSScriptRoot "logs"
New-Item -ItemType Directory -Force -Path $logs | Out-Null

$logFile = Join-Path $logs ("mt5_bridge_" + (Get-Date -Format "yyyy-MM-dd_HHmmss") + ".log")
$py = "C:\Python313\python.exe"
$script = Join-Path $PSScriptRoot "mt5_bridge.py"

"[run_forever] starting supervisor at $(Get-Date -Format o)" | Out-File -FilePath $logFile -Append -Encoding utf8

while ($true) {
  try {
    "[run_forever] launching bridge at $(Get-Date -Format o)" | Out-File -FilePath $logFile -Append -Encoding utf8

    # IMPORTANT: avoid PowerShell treating native STDERR as a terminating error (ErrorActionPreference=Stop).
    # Run through cmd redirection instead of piping to Out-File.
    $cmd = "cmd.exe"
    # Run via cmd.exe so redirections (>> and 2>>&1) work reliably.
    # Use PowerShell-escaped quotes (`") inside the cmd /c string.
    $args = @(
      "/c",
      "`"$py`" -u `"$script`" >> `"$logFile`" 2>>&1"
    )
    & $cmd @args

    "[run_forever] bridge exited (code=$LASTEXITCODE) at $(Get-Date -Format o)" | Out-File -FilePath $logFile -Append -Encoding utf8
  } catch {
    "[run_forever] error: $($_.Exception.Message) at $(Get-Date -Format o)" | Out-File -FilePath $logFile -Append -Encoding utf8
  }
  Start-Sleep -Seconds 5
}

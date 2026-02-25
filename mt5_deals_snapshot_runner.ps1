$ErrorActionPreference = 'Stop'
$root = 'C:\Users\svmal\clawd'
$logDir = Join-Path $root 'logs'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null

$ts = Get-Date -Format 'yyyy-MM-dd_HH-mm-ss'
$logFile = Join-Path $logDir ("mt5_deals_snapshot_runner_$ts.log")

"[$(Get-Date -Format o)] Starting MT5 deals snapshot" | Out-File -FilePath $logFile -Encoding utf8

try {
  . (Join-Path $root 'mt5_env.ps1')

  $py = 'python'
  $script = Join-Path $root 'mt5_deals_snapshot.py'

  & $py $script *>> $logFile
  $code = $LASTEXITCODE

  if ($code -ne 0) {
    "[$(Get-Date -Format o)] FAILED exit=$code" | Add-Content -Path $logFile -Encoding utf8
    exit $code
  }

  "[$(Get-Date -Format o)] OK" | Add-Content -Path $logFile -Encoding utf8
  exit 0
}
catch {
  "[$(Get-Date -Format o)] EXCEPTION: $($_.Exception.Message)" | Add-Content -Path $logFile -Encoding utf8
  exit 1
}

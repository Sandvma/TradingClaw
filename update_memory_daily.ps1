Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

$memoryDir = Join-Path $root 'memory'
if (-not (Test-Path $memoryDir)) {
  New-Item -ItemType Directory -Path $memoryDir | Out-Null
}

$today = Get-Date -Format 'yyyy-MM-dd'
$dailyPath = Join-Path $memoryDir ("$today.md")

# Create today's daily memory file if missing (do not overwrite)
if (-not (Test-Path $dailyPath)) {
  @(
    "# $today"
    ""
    "(Auto-created by update_memory_daily.ps1)"
    ""
  ) | Set-Content -Path $dailyPath -Encoding UTF8
}

# Ensure long-term memory file exists
$longTermPath = Join-Path $root 'MEMORY.md'
if (-not (Test-Path $longTermPath)) {
  "# MEMORY\n" | Set-Content -Path $longTermPath -Encoding UTF8
}

# Append a small run marker to today's file (idempotent per day)
$marker = "- Daily memory update ran at $(Get-Date -Format 'HH:mm:ss') (America/Costa_Rica)"
$existing = Get-Content -Path $dailyPath -ErrorAction SilentlyContinue
if ($existing -notcontains $marker) {
  Add-Content -Path $dailyPath -Value $marker -Encoding UTF8
}

# Optionally commit+push if there are changes
$pushScript = Join-Path $root 'push_daily.ps1'
if (Test-Path $pushScript) {
  try {
    & powershell -NoProfile -ExecutionPolicy Bypass -File $pushScript | Out-Null
  } catch {
    # Don't fail the memory update just because git push failed.
  }
}

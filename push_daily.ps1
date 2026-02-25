Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

# Ensure git is available
$git = Get-Command git -ErrorAction Stop | Select-Object -ExpandProperty Source

# Only proceed if we are in a repo
& $git rev-parse --is-inside-work-tree | Out-Null

# If no changes, exit quietly
$changes = & $git status --porcelain
if (-not $changes) {
  Write-Output 'NO_CHANGES'
  exit 0
}

# Stage all changes (respects .gitignore)
& $git add -A

# Commit message
$ts = Get-Date -Format 'yyyy-MM-dd'
$msg = "${ts}: daily update"

# Commit (allow empty message? no)
& $git commit -m $msg | Out-Null

# Push
& $git push | Out-Null

Write-Output 'PUSHED'

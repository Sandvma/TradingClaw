param(
  [string]$OutDir = $(Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) 'backups'),
  [switch]$NonInteractive
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$root = Split-Path -Parent $MyInvocation.MyCommand.Path

$outDir = $OutDir
New-Item -ItemType Directory -Force -Path $outDir | Out-Null

$stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
$stage = Join-Path $outDir ("stage_$stamp")
New-Item -ItemType Directory -Force -Path $stage | Out-Null

function Copy-IfExists($src, $dstRel) {
  if (Test-Path $src) {
    $dst = Join-Path $stage $dstRel
    $parent = Split-Path -Parent $dst
    New-Item -ItemType Directory -Force -Path $parent | Out-Null
    Copy-Item -Recurse -Force $src $dst
  }
}

# --- What we back up (sensitive + memory) ---
# Memory
Copy-IfExists (Join-Path $root 'MEMORY.md') 'MEMORY.md'
Copy-IfExists (Join-Path $root 'memory') 'memory'
Copy-IfExists (Join-Path $root 'docs') 'docs'

# Local secrets / credentials (DO NOT commit to GitHub)
Copy-IfExists (Join-Path $root 'mt5_env.ps1') 'secrets/mt5_env.ps1'
Copy-IfExists (Join-Path $root 'mt5_bridge_token.txt') 'secrets/mt5_bridge_token.txt'
Copy-IfExists (Join-Path $root 'sandro_telegram.session') 'secrets/sandro_telegram.session'
Copy-IfExists (Join-Path $root 'google_token.json') 'secrets/google_token.json'
Copy-IfExists (Join-Path $root 'google_oauth_client.json') 'secrets/google_oauth_client.json'
Copy-IfExists (Join-Path $root 'telegram_qr.png') 'secrets/telegram_qr.png'

# Clawdbot gateway config (contains API keys / bot tokens)
$clawdbotConfig = Join-Path $env:USERPROFILE '.clawdbot\clawdbot.json'
Copy-IfExists $clawdbotConfig 'secrets/clawdbot.json'

# Small operational journals (optional but useful)
Copy-IfExists (Join-Path $root 'logs\vip_actions.jsonl') 'logs/vip_actions.jsonl'
Copy-IfExists (Join-Path $root 'logs\mt5_bridge_state.json') 'logs/mt5_bridge_state.json'
# Last 7 days of trade journals / deals (if present)
Get-ChildItem (Join-Path $root 'logs') -Filter 'mt5_trades_*.jsonl' -ErrorAction SilentlyContinue |
  Sort-Object LastWriteTime -Descending |
  Select-Object -First 7 |
  ForEach-Object { Copy-IfExists $_.FullName (Join-Path 'logs' $_.Name) }
Get-ChildItem (Join-Path $root 'logs') -Filter 'mt5_deals_*.json' -ErrorAction SilentlyContinue |
  Sort-Object LastWriteTime -Descending |
  Select-Object -First 7 |
  ForEach-Object { Copy-IfExists $_.FullName (Join-Path 'logs' $_.Name) }

# Manifest (hashes)
$manifest = Join-Path $outDir ("manifest_$stamp.txt")
Get-ChildItem -Recurse $stage -File |
  ForEach-Object {
    $h = Get-FileHash -Algorithm SHA256 $_.FullName
    "{0}  {1}" -f $h.Hash, ($_.FullName.Substring($stage.Length+1))
  } | Set-Content -Encoding utf8 $manifest

# --- Create encrypted ZIP (requires 7-Zip) ---
$zipPath = Join-Path $outDir ("clawdbot_sensitive_$stamp.zip")
$cmd7z = Get-Command 7z -ErrorAction SilentlyContinue
$sevenZip = if ($cmd7z) { $cmd7z.Source } else { $null }
if (-not $sevenZip) {
  # Common install location fallback
  $fallback = 'C:\\Program Files\\7-Zip\\7z.exe'
  if (Test-Path $fallback) { $sevenZip = $fallback }
}
if (-not $sevenZip) {
  Write-Output 'ERROR: 7-Zip (7z.exe) not found. Install it (winget install -e --id 7zip.7zip).'
  exit 2
}

# Password handling:
# - If secrets\backup_zip_pwd.dpapi.txt exists, use it (DPAPI encrypted for this user)
# - Else prompt (unless -NonInteractive)
$pwdFile = Join-Path $root 'secrets\backup_zip_pwd.dpapi.txt'
$sec = $null
if (Test-Path $pwdFile) {
  $enc = (Get-Content -Raw -Encoding utf8 $pwdFile).Trim()
  # Handle possible UTF-8 BOM at start of file
  if ($enc.Length -gt 0 -and [int][char]$enc[0] -eq 0xFEFF) {
    $enc = $enc.Substring(1)
  }
  $sec = ConvertTo-SecureString $enc
} elseif ($NonInteractive) {
  Write-Output 'ERROR: backup password not configured. Run set_backup_zip_password.ps1 first.'
  exit 3
} else {
  $sec = Read-Host 'Enter ZIP password (will not echo)' -AsSecureString
}

$ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec)
try {
  $pwd = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr)
} finally {
  [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr)
}

# Build archive
& $sevenZip a -tzip $zipPath (Join-Path $stage '*') ("-p$pwd") -mem=AES256 -mx=9 | Out-Null

# cleanup
Remove-Item -Recurse -Force $stage

Write-Output "CREATED: $zipPath"
Write-Output "MANIFEST: $manifest"
Write-Output "NOTE: Upload this ZIP to your cloud folder. Keep the password safe (it is not stored in the ZIP)."

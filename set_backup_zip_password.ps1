Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$secretsDir = Join-Path $root 'secrets'
New-Item -ItemType Directory -Force -Path $secretsDir | Out-Null

$path = Join-Path $secretsDir 'backup_zip_pwd.dpapi.txt'

$sec = Read-Host 'Set backup ZIP password (will not echo)' -AsSecureString
$enc = $sec | ConvertFrom-SecureString
$enc | Set-Content -Encoding utf8 $path

Write-Output "SAVED: $path"
Write-Output 'Note: password is stored encrypted with DPAPI for this Windows user. You must still remember the password for recovery.'

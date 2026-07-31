param(
    [string]$Destination = ".\backups"
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

$PidFile = ".\.runtime\app.pid"
if (Test-Path $PidFile) {
    throw "Stop the app before creating a consistent backup."
}

$Timestamp = Get-Date -Format "yyyyMMdd_HHmmss"
$DestinationPath = Resolve-Path -Path (New-Item -ItemType Directory -Force $Destination)
$Staging = Join-Path $env:TEMP "medical_review_backup_$Timestamp"
$Archive = Join-Path $DestinationPath "medical_review_backup_$Timestamp.zip"

New-Item -ItemType Directory -Force $Staging | Out-Null

if (Test-Path ".\data\medical_review.db") {
    New-Item -ItemType Directory -Force (Join-Path $Staging "data") | Out-Null
    Copy-Item ".\data\medical_review.db" (Join-Path $Staging "data\medical_review.db")
}

if (Test-Path ".\workspace\projects") {
    New-Item -ItemType Directory -Force (Join-Path $Staging "workspace") | Out-Null
    Copy-Item ".\workspace\projects" (Join-Path $Staging "workspace\projects") -Recurse
}

Compress-Archive -Path (Join-Path $Staging "*") -DestinationPath $Archive -Force
Remove-Item $Staging -Recurse -Force
Write-Host "Backup created: $Archive" -ForegroundColor Green
Write-Host "The backup intentionally excludes .env, API keys, cache, and logs."

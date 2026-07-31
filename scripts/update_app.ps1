param([switch]$SkipTests)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

if ((git status --porcelain).Count -gt 0) {
    throw "Working tree is not clean. Commit or restore changes before updating."
}

& ".\scripts\stop_app.ps1"
git switch main
git pull --ff-only origin main

$Python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) {
    py -m venv ".venv"
}

& $Python -m pip install -r ".\requirements.txt"
& $Python ".\release_check_cli.py" --strict

if (-not $SkipTests) {
    & $Python -m pytest -q
}

Write-Host "Update completed. Start the app with .\scripts\start_app.ps1" -ForegroundColor Green

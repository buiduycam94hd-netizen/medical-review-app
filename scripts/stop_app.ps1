$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$PidFile = Join-Path $ProjectRoot ".runtime\app.pid"

if (-not (Test-Path $PidFile)) {
    Write-Host "No runtime PID file was found."
    exit 0
}

$ProcessId = [int](Get-Content $PidFile -Raw).Trim()
$Process = Get-Process -Id $ProcessId -ErrorAction SilentlyContinue

if ($null -ne $Process) {
    Stop-Process -Id $ProcessId
    Write-Host "Medical Review App stopped. PID: $ProcessId" -ForegroundColor Green
}
else {
    Write-Host "The recorded process is no longer running."
}

Remove-Item $PidFile -ErrorAction SilentlyContinue

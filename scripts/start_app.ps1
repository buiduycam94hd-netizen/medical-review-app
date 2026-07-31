param(
    [switch]$Lan,
    [int]$Port = 8000,
    [switch]$SkipInstall
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

$Python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"

if (-not (Test-Path $Python)) {
    py -m venv ".venv"
}

if (-not $SkipInstall) {
    & $Python -m pip install -r ".\requirements.txt"
    if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed." }
}

& $Python ".\release_check_cli.py" --strict
if ($LASTEXITCODE -ne 0) {
    throw "Release diagnostics failed. Fix the reported checks before startup."
}

$Arguments = @(".\run_pwa.py", "--port", "$Port")
$Url = "http://127.0.0.1:$Port"

if ($Lan) {
    if ([string]::IsNullOrWhiteSpace($env:MEDREVIEW_ACCESS_TOKEN)) {
        $Bytes = New-Object byte[] 24
        $Rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()

        try {
            $Rng.GetBytes($Bytes)
        }
        finally {
            $Rng.Dispose()
        }
        $env:MEDREVIEW_ACCESS_TOKEN = [Convert]::ToBase64String($Bytes)
    }

    $Arguments += "--lan"
    $Url = "http://127.0.0.1:$Port"
    Write-Host "LAN access token for this server session:" -ForegroundColor Yellow
    Write-Host $env:MEDREVIEW_ACCESS_TOKEN -ForegroundColor Cyan
    Write-Host "Enter this token in the PWA on each LAN device. It is not saved to disk."
}

$Process = Start-Process `
    -FilePath $Python `
    -ArgumentList $Arguments `
    -WorkingDirectory $ProjectRoot `
    -PassThru

$Ready = $false
for ($Attempt = 0; $Attempt -lt 30; $Attempt++) {
    Start-Sleep -Seconds 1
    try {
        $Health = Invoke-RestMethod -Uri "$Url/api/health" -TimeoutSec 2
        if ($Health.status -eq "ok") {
            $Ready = $true
            break
        }
    }
    catch {
        if ($Process.HasExited) { break }
    }
}

if (-not $Ready) {
    if (-not $Process.HasExited) { Stop-Process -Id $Process.Id -Force }
    throw "The backend did not become ready. Run python .\run_pwa.py to inspect the error."
}

Start-Process $Url
Write-Host "Medical Review App started. PID: $($Process.Id)" -ForegroundColor Green
Write-Host "URL: $Url"

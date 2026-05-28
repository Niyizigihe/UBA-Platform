$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Backend = Join-Path $Root "backend"
$Frontend = Join-Path $Root "frontend"
$Python = Join-Path $Root "venv\Scripts\python.exe"

Write-Host "Starting UBA Platform..." -ForegroundColor Green

$principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
$isAdmin = $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)

function Start-OptionalService($Name) {
    $svc = Get-Service -Name $Name -ErrorAction SilentlyContinue
    if (-not $svc) {
        Write-Host "Service '$Name' was not found. Skipping." -ForegroundColor Yellow
        return
    }
    if ($svc.Status -eq "Running") {
        Write-Host "Service '$Name' is already running." -ForegroundColor DarkGray
        return
    }
    if (-not $isAdmin) {
        Write-Host "Service '$Name' needs Administrator PowerShell to start. Skipping." -ForegroundColor Yellow
        return
    }
    Start-Service -Name $Name
    Write-Host "Started service '$Name'." -ForegroundColor Green
}

Start-OptionalService "MongoDB"
Start-OptionalService "elasticsearch-service-x64"

Write-Host "Waiting 10 seconds for local services..." -ForegroundColor Yellow
Start-Sleep -Seconds 10

Write-Host "Starting backend..." -ForegroundColor Green
Start-Process -WorkingDirectory $Backend -FilePath $Python -ArgumentList @("-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--reload")

Write-Host "Starting frontend..." -ForegroundColor Green
Start-Process -WorkingDirectory $Frontend -FilePath "npm.cmd" -ArgumentList @("run", "dev")

Write-Host "Dashboard: http://localhost:5173" -ForegroundColor Green
Write-Host "Backend:   http://localhost:8000/health" -ForegroundColor Green
Write-Host "Login:     admin / admin12345 (change after first login)" -ForegroundColor Yellow

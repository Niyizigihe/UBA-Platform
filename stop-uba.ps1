$ErrorActionPreference = "SilentlyContinue"

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Run = Join-Path $Root ".run"
$BackendPidFile = Join-Path $Run "backend.pid"
$FrontendPidFile = Join-Path $Run "frontend.pid"
$CollectorPidFile = Join-Path $Run "collector.pid"

function Stop-ManagedProcess {
    param([string]$PidFile, [string]$Name)
    if (-not (Test-Path -LiteralPath $PidFile)) {
        return
    }
    try {
        $pidValue = [int](Get-Content -LiteralPath $PidFile | Select-Object -First 1)
        $proc = Get-Process -Id $pidValue -ErrorAction SilentlyContinue
        if ($proc) {
            Stop-Process -Id $pidValue -Force -ErrorAction SilentlyContinue
            Write-Host "Stopped $Name process ($pidValue)." -ForegroundColor Yellow
        }
    } catch {
    }
    Remove-Item -LiteralPath $PidFile -Force -ErrorAction SilentlyContinue
}

function Stop-OptionalService {
    param([string]$Name)
    $svc = Get-Service -Name $Name -ErrorAction SilentlyContinue
    if (-not $svc) {
        return
    }
    if ($svc.Status -eq "Running") {
        Stop-Service -Name $Name -Force -ErrorAction SilentlyContinue
        Write-Host "Stopped service '$Name'." -ForegroundColor Yellow
    }
}

function Stop-ListeningProcess {
    param([int]$Port, [string]$Name)
    try {
        $listeners = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue |
            Select-Object -ExpandProperty OwningProcess -Unique
        foreach ($pidValue in $listeners) {
            if ($pidValue -and $pidValue -ne $PID) {
                Stop-Process -Id $pidValue -Force -ErrorAction SilentlyContinue
                Write-Host "Stopped $Name listener on port $Port (PID $pidValue)." -ForegroundColor Yellow
            }
        }
    } catch {
    }
}

Stop-ManagedProcess -PidFile $BackendPidFile -Name "backend"
Stop-ManagedProcess -PidFile $FrontendPidFile -Name "frontend"
Stop-ManagedProcess -PidFile $CollectorPidFile -Name "collector"

Stop-ListeningProcess -Port 8000 -Name "backend"
Stop-ListeningProcess -Port 5173 -Name "frontend"

Stop-OptionalService -Name "winlogbeat"
Stop-OptionalService -Name "elasticsearch-service-x64"
Stop-OptionalService -Name "MongoDB"

Write-Host "UBA Platform processes and services stopped." -ForegroundColor Green

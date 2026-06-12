$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Backend = Join-Path $Root "backend"
$Frontend = Join-Path $Root "frontend"
$Python = Join-Path $Root "venv\Scripts\python.exe"
$CollectorScript = Join-Path $Root "scripts\collect-browser-history.ps1"
$AuditScript = Join-Path $Root "scripts\enable-endpoint-auditing.ps1"
$SyncConfigScript = Join-Path $Root "scripts\sync-endpoint-config.ps1"
$Logs = Join-Path $Root "logs"
$Run = Join-Path $Root ".run"
$BackendLog = Join-Path $Logs "backend.log"
$FrontendLog = Join-Path $Logs "frontend.log"
$CollectorLog = Join-Path $Logs "collector.log"
$CombinedLog = Join-Path $Logs "combined.log"
$WinlogbeatServiceLogDir = "C:\ProgramData\winlogbeat\Logs"
$ElasticLogDir = "C:\Users\Niyizigihe 10\Desktop\winlog beat\elasticsearch-9.4.1\logs"
$BackendPidFile = Join-Path $Run "backend.pid"
$FrontendPidFile = Join-Path $Run "frontend.pid"
$CollectorPidFile = Join-Path $Run "collector.pid"
$BackendHealthUrl = "http://127.0.0.1:8000/health"
$FrontendUrl = "http://127.0.0.1:5173"
$SysmonExe = "C:\Users\Niyizigihe 10\Desktop\winlog beat\Sysmon\Sysmon64.exe"
$SysmonConfig = "C:\Users\Niyizigihe 10\Desktop\winlog beat\Sysmon\sysmonconfig-export.xml"

New-Item -ItemType Directory -Force -Path $Logs | Out-Null
New-Item -ItemType Directory -Force -Path $Run | Out-Null

Write-Host "Starting UBA Platform..." -ForegroundColor Green

$principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
$isAdmin = $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)

function Get-EnvValue {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [Parameter(Mandatory = $true)][string]$Name
    )
    if (-not (Test-Path -LiteralPath $Path)) {
        return $null
    }
    $line = Get-Content -LiteralPath $Path | Where-Object { $_ -match "^\s*$Name=" } | Select-Object -First 1
    if (-not $line) {
        return $null
    }
    return ($line -split "=", 2)[1].Trim()
}

function Write-LogBanner {
    param([string]$Path, [string]$Title)
    $content = @(
        "[$([DateTime]::Now.ToString('s'))] $Title"
        "Workspace: $Root"
        ""
    )
    for ($attempt = 0; $attempt -lt 5; $attempt++) {
        try {
            Set-Content -LiteralPath $Path -Encoding utf8 -Value $content
            return
        } catch {
            Start-Sleep -Milliseconds 400
        }
    }
    try {
        Add-Content -LiteralPath $Path -Encoding utf8 -Value $content
    } catch {
        Write-Host "Could not reset log banner for $Path; continuing." -ForegroundColor Yellow
    }
}

function Write-CombinedBanner {
    $content = @(
        "[$([DateTime]::Now.ToString('s'))] UBA combined runtime log"
        "Workspace: $Root"
        ""
    )
    for ($attempt = 0; $attempt -lt 5; $attempt++) {
        try {
            Set-Content -LiteralPath $CombinedLog -Encoding utf8 -Value $content
            return
        } catch {
            Start-Sleep -Milliseconds 400
        }
    }
    try {
        Add-Content -LiteralPath $CombinedLog -Encoding utf8 -Value $content
    } catch {
        Write-Host "Could not reset combined log banner; continuing." -ForegroundColor Yellow
    }
}

function Start-OptionalService {
    param([string]$Name)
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

function Restart-OptionalService {
    param([string]$Name)
    $svc = Get-Service -Name $Name -ErrorAction SilentlyContinue
    if (-not $svc) {
        Write-Host "Service '$Name' was not found. Skipping restart." -ForegroundColor Yellow
        return
    }
    if (-not $isAdmin) {
        Write-Host "Service '$Name' needs Administrator PowerShell to restart. Skipping." -ForegroundColor Yellow
        return
    }
    Restart-Service -Name $Name -Force
    Write-Host "Restarted service '$Name'." -ForegroundColor Green
}

function Reload-SysmonConfig {
    if (-not $isAdmin) {
        Write-Host "Sysmon reload needs Administrator PowerShell. Skipping." -ForegroundColor Yellow
        return
    }
    if (-not (Test-Path -LiteralPath $SysmonExe) -or -not (Test-Path -LiteralPath $SysmonConfig)) {
        Write-Host "Sysmon executable or config not found. Skipping reload." -ForegroundColor Yellow
        return
    }
    & $SysmonExe -c $SysmonConfig | Out-Host
    Write-Host "Reloaded Sysmon configuration." -ForegroundColor Green
}

function Stop-ManagedProcess {
    param([string]$PidFile, [string]$Name)
    if (-not (Test-Path -LiteralPath $PidFile)) {
        return
    }
    try {
        $pidValue = [int](Get-Content -LiteralPath $PidFile -ErrorAction Stop | Select-Object -First 1)
        $proc = Get-Process -Id $pidValue -ErrorAction SilentlyContinue
        if ($proc) {
            Stop-Process -Id $pidValue -Force -ErrorAction SilentlyContinue
            Write-Host "Stopped previous $Name process ($pidValue)." -ForegroundColor DarkGray
        }
    } catch {
    }
    Remove-Item -LiteralPath $PidFile -Force -ErrorAction SilentlyContinue
}

function Stop-ListeningProcess {
    param(
        [Parameter(Mandatory = $true)][int]$Port,
        [Parameter(Mandatory = $true)][string]$Name
    )
    try {
        $listeners = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue |
            Select-Object -ExpandProperty OwningProcess -Unique
        foreach ($pidValue in $listeners) {
            if ($pidValue -and $pidValue -ne $PID) {
                Stop-Process -Id $pidValue -Force -ErrorAction SilentlyContinue
                Write-Host "Stopped existing $Name listener on port $Port (PID $pidValue)." -ForegroundColor DarkGray
            }
        }
    } catch {
    }
}

function Test-HttpReady {
    param([string]$Url, [int]$TimeoutSeconds = 60)
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        try {
            Invoke-RestMethod -Uri $Url -Method Get -TimeoutSec 5 | Out-Null
            return $true
        } catch {
            Start-Sleep -Seconds 2
        }
    }
    return $false
}

function Test-TcpReady {
    param([string]$TargetHost, [int]$Port, [int]$TimeoutSeconds = 60)
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        try {
            $client = New-Object System.Net.Sockets.TcpClient
            $async = $client.BeginConnect($TargetHost, $Port, $null, $null)
            $ok = $async.AsyncWaitHandle.WaitOne(2000, $false)
            if ($ok -and $client.Connected) {
                $client.EndConnect($async)
                $client.Close()
                return $true
            }
            $client.Close()
        } catch {
        }
        Start-Sleep -Seconds 2
    }
    return $false
}

function Start-BackgroundPowerShell {
    param(
        [Parameter(Mandatory = $true)][string]$Command,
        [Parameter(Mandatory = $true)][string]$Name,
        [Parameter(Mandatory = $true)][string]$PidFile
    )
    $proc = Start-Process -WindowStyle Hidden -WorkingDirectory $Root -FilePath "powershell.exe" -ArgumentList @(
        "-NoProfile",
        "-ExecutionPolicy", "Bypass",
        "-Command", $Command
    ) -PassThru
    Set-Content -LiteralPath $PidFile -Value $proc.Id
    Write-Host "Started $Name process ($($proc.Id))." -ForegroundColor Green
    return $proc
}

$EnvPath = Join-Path $Root ".env"
$AgentToken = Get-EnvValue -Path $EnvPath -Name "AGENT_API_TOKEN"
if (-not $AgentToken) {
    throw "AGENT_API_TOKEN is missing from .env. Set it before running start-uba.ps1."
}

if (-not (Test-Path -LiteralPath $Python)) {
    throw "Python virtual environment not found at $Python"
}
if (-not (Test-Path -LiteralPath $CollectorScript)) {
    throw "Collector script not found at $CollectorScript"
}

Stop-ManagedProcess -PidFile $BackendPidFile -Name "backend"
Stop-ManagedProcess -PidFile $FrontendPidFile -Name "frontend"
Stop-ManagedProcess -PidFile $CollectorPidFile -Name "collector"
Stop-ListeningProcess -Port 8000 -Name "backend"
Stop-ListeningProcess -Port 5173 -Name "frontend"

Start-Sleep -Seconds 2

Write-LogBanner -Path $BackendLog -Title "UBA backend log"
Write-LogBanner -Path $FrontendLog -Title "UBA frontend log"
Write-LogBanner -Path $CollectorLog -Title "UBA browser history collector log"
Write-CombinedBanner

Start-OptionalService "MongoDB"
Start-OptionalService "elasticsearch-service-x64"
Start-OptionalService "winlogbeat"

if ($isAdmin -and (Test-Path -LiteralPath $AuditScript)) {
    if (Test-Path -LiteralPath $SyncConfigScript) {
        Write-Host "Syncing Winlogbeat and Sysmon endpoint config..." -ForegroundColor Yellow
        powershell.exe -NoProfile -ExecutionPolicy Bypass -File $SyncConfigScript
    }
    Write-Host "Applying Windows audit prerequisites..." -ForegroundColor Yellow
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File $AuditScript
    Reload-SysmonConfig
    Restart-OptionalService "winlogbeat"
}

Write-Host "Waiting 10 seconds for local services..." -ForegroundColor Yellow
Start-Sleep -Seconds 10

$backendCommand = @"
& '$Python' -m uvicorn main:app --app-dir '$Backend' --host 0.0.0.0 --port 8000 2>&1 | Tee-Object -FilePath '$BackendLog' -Append | Tee-Object -FilePath '$CombinedLog' -Append
"@

$frontendCommand = @"
Set-Location -LiteralPath '$Frontend'
npm.cmd run dev 2>&1 | Tee-Object -FilePath '$FrontendLog' -Append | Tee-Object -FilePath '$CombinedLog' -Append
"@

$collectorCommand = @"
`$env:UBA_AGENT_TOKEN = '$AgentToken'
`$env:UBA_API_URL = 'http://127.0.0.1:8000'
while (`$true) {
    try {
        powershell.exe -NoProfile -ExecutionPolicy Bypass -File '$CollectorScript' 2>&1 | Tee-Object -FilePath '$CollectorLog' -Append
    } catch {
        `$message = `[string]`$_.Exception.Message
        `$message | Tee-Object -FilePath '$CollectorLog' -Append
    }
    Start-Sleep -Seconds 60
}
"@

Write-Host "Starting backend..." -ForegroundColor Green
Start-BackgroundPowerShell -Command $backendCommand -Name "backend" -PidFile $BackendPidFile | Out-Null

if (-not (Test-HttpReady -Url $BackendHealthUrl -TimeoutSeconds 75)) {
    Write-Host "Backend did not become healthy. Check $BackendLog" -ForegroundColor Red
    Get-Content -LiteralPath $BackendLog -Tail 80
    exit 1
}

Write-Host "Starting frontend..." -ForegroundColor Green
Start-BackgroundPowerShell -Command $frontendCommand -Name "frontend" -PidFile $FrontendPidFile | Out-Null

if (-not (Test-TcpReady -TargetHost "127.0.0.1" -Port 5173 -TimeoutSeconds 60)) {
    Write-Host "Frontend did not open port 5173. Check $FrontendLog" -ForegroundColor Red
    Get-Content -LiteralPath $FrontendLog -Tail 80
    exit 1
}

Write-Host "Starting browser history collector..." -ForegroundColor Green
Start-BackgroundPowerShell -Command $collectorCommand -Name "collector" -PidFile $CollectorPidFile | Out-Null

Write-Host "Dashboard:    http://localhost:5173" -ForegroundColor Green
Write-Host "Backend:      http://localhost:8000/health" -ForegroundColor Green
Write-Host "Backend log:  $BackendLog" -ForegroundColor DarkGray
Write-Host "Frontend log: $FrontendLog" -ForegroundColor DarkGray
Write-Host "Collector log:$CollectorLog" -ForegroundColor DarkGray
Write-Host "Combined log: $CombinedLog" -ForegroundColor DarkGray
if (Test-Path -LiteralPath $WinlogbeatServiceLogDir) {
    Write-Host "Winlogbeat logs: $WinlogbeatServiceLogDir" -ForegroundColor DarkGray
}
if (Test-Path -LiteralPath $ElasticLogDir) {
    Write-Host "Elasticsearch logs: $ElasticLogDir" -ForegroundColor DarkGray
}
Write-Host "Login:        admin / admin12345" -ForegroundColor Yellow
Write-Host ""
Write-Host "Streaming combined logs below. Press Ctrl+C to stop log tailing; services keep running." -ForegroundColor Cyan
$tailPaths = @($CombinedLog, $CollectorLog)
if (Test-Path -LiteralPath $WinlogbeatServiceLogDir) {
    $winlogbeatLatest = Get-ChildItem -LiteralPath $WinlogbeatServiceLogDir -Filter "*.log" -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if ($winlogbeatLatest) {
        $tailPaths += $winlogbeatLatest.FullName
    }
}
if (Test-Path -LiteralPath $ElasticLogDir) {
    $elasticLatest = Get-ChildItem -LiteralPath $ElasticLogDir -Filter "*.log" -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if ($elasticLatest) {
        $tailPaths += $elasticLatest.FullName
    }
}
Get-Content -LiteralPath $tailPaths -Wait

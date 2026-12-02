$ErrorActionPreference = 'Stop'
$botRoot = 'C:\DadTvPlay-Pilot'
$backend = Join-Path $botRoot 'backend'
$sourceRoot = Split-Path -Parent $PSScriptRoot
$botService = 'DadTvBot'
$dashboardService = 'DadTvDashboard'
$nssm = 'C:\nssm-2.24\win64\nssm.exe'
$python = Join-Path $botRoot '.venv\Scripts\python.exe'
$files = @(
    'backend\main.py',
    'backend\dashboard_server.py',
    'backend\bot\analytics.py',
    'backend\bot\commerce_analytics.py',
    'backend\bot\dashboard_session.py',
    'backend\bot\historical_analytics.py',
    'backend\bot\intent_model.py',
    'backend\bot\repository.py',
    'backend\bot\model\intent_apf3.json',
    'backend\dashboard\index.html',
    'backend\dashboard\dashboard.css',
    'backend\dashboard\dashboard.js'
)

if ((Get-Service -Name $botService).Status -ne 'Stopped') {
    throw 'Deten DadTvBot antes de abrir el panel independiente.'
}
foreach ($path in @($nssm, $python, (Join-Path $backend '.env'))) {
    if (-not (Test-Path -LiteralPath $path)) { throw "Falta un componente de la VM: $path" }
}
$oldMode = (Get-CimInstance Win32_Service -Filter "Name='$botService'").StartMode
$backupRoot = Join-Path $botRoot ('backup-dashboard-only-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
$existing = @()
$created = @()
foreach ($relative in $files) {
    $source = Join-Path $sourceRoot $relative
    $target = Join-Path $botRoot $relative
    if (-not (Test-Path -LiteralPath $source)) { throw "Falta en el paquete: $relative" }
    if (Test-Path -LiteralPath $target) {
        $backup = Join-Path $backupRoot $relative
        New-Item -ItemType Directory -Path (Split-Path -Parent $backup) -Force | Out-Null
        Copy-Item -LiteralPath $target -Destination $backup
        $existing += $relative
    } else { $created += $relative }
}

try {
    $priorDashboard = Get-Service -Name $dashboardService -ErrorAction SilentlyContinue
    if ($priorDashboard -and $priorDashboard.Status -eq 'Running') {
        Stop-Service -Name $dashboardService -Force
        (Get-Service -Name $dashboardService).WaitForStatus('Stopped', [TimeSpan]::FromSeconds(20))
    }
    foreach ($relative in $files) {
        $source = Join-Path $sourceRoot $relative
        $target = Join-Path $botRoot $relative
        New-Item -ItemType Directory -Path (Split-Path -Parent $target) -Force | Out-Null
        Copy-Item -LiteralPath $source -Destination $target -Force
        if ((Get-FileHash -LiteralPath $source).Hash -ne (Get-FileHash -LiteralPath $target).Hash) {
            throw "La copia no coincide: $relative"
        }
    }
    Push-Location $backend
    try {
        & $python -c 'import main; from dashboard_server import create_app; create_app()'
        if ($LASTEXITCODE -ne 0) { throw 'La configuracion del panel no paso la verificacion.' }
    } finally { Pop-Location }

    if (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue) {
        throw 'El puerto 8000 esta ocupado. No se inicio el panel.'
    }
    if (-not $priorDashboard) {
        & $nssm install $dashboardService $python '-m' 'uvicorn' 'dashboard_server:create_app' '--factory' '--host' '127.0.0.1' '--port' '8000' '--no-access-log' | Out-Null
        if ($LASTEXITCODE -ne 0) { throw 'NSSM no pudo instalar DadTvDashboard.' }
    }
    & $nssm set $dashboardService Application $python | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'NSSM no pudo actualizar Application.' }
    & $nssm set $dashboardService AppParameters '-m uvicorn dashboard_server:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log' | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'NSSM no pudo actualizar AppParameters.' }
    & $nssm set $dashboardService AppDirectory $backend | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'NSSM no pudo actualizar AppDirectory.' }
    $dataDir = 'C:\DadTvBotData'
    New-Item -ItemType Directory -Path $dataDir -Force | Out-Null
    & $nssm set $dashboardService AppStdout (Join-Path $dataDir 'dashboard.stdout.log') | Out-Null
    & $nssm set $dashboardService AppStderr (Join-Path $dataDir 'dashboard.stderr.log') | Out-Null
    Set-Service -Name $botService -StartupType Manual
    Set-Service -Name $dashboardService -StartupType Automatic
    Start-Service -Name $dashboardService
    $ready = $false
    for ($attempt = 0; $attempt -lt 30; $attempt++) {
        Start-Sleep -Seconds 1
        try {
            $health = Invoke-RestMethod 'http://127.0.0.1:8000/health' -TimeoutSec 2
            if ($health.ok -eq $true -and $health.mode -eq 'dashboard_only') {
                $ready = $true
                break
            }
        } catch { }
    }
    if (-not $ready) { throw 'El panel no respondio en /health como dashboard_only.' }
    if ((Get-Service -Name $botService).Status -ne 'Stopped') {
        throw 'DadTvBot se activo inesperadamente; revisa los servicios.'
    }
    Write-Host "Panel activo en localhost:8000; DadTvBot sigue Stopped. Respaldo: $backupRoot"
} catch {
    Stop-Service -Name $dashboardService -ErrorAction SilentlyContinue
    foreach ($relative in $existing) {
        Copy-Item -LiteralPath (Join-Path $backupRoot $relative) -Destination (Join-Path $botRoot $relative) -Force
    }
    foreach ($relative in $created) {
        $target = Join-Path $botRoot $relative
        if (Test-Path -LiteralPath $target -PathType Leaf) { Remove-Item -LiteralPath $target -Force }
    }
    $restore = switch ($oldMode) { 'Auto' { 'Automatic' } 'Disabled' { 'Disabled' } default { 'Manual' } }
    Set-Service -Name $botService -StartupType $restore -ErrorAction SilentlyContinue
    if ($priorDashboard -and $priorDashboard.Status -eq 'Running') {
        Start-Service -Name $dashboardService -ErrorAction SilentlyContinue
    }
    throw
}

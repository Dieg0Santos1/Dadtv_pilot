$ErrorActionPreference = 'Stop'
$botRoot = 'C:\DadTvPlay-Pilot'
$serviceName = 'DadTvBot'
$sourceRoot = Split-Path -Parent $PSScriptRoot
$files = @(
    'backend\main.py',
    'backend\bot\analytics.py',
    'backend\bot\commerce_analytics.py',
    'backend\bot\dashboard_session.py',
    'backend\bot\engine.py',
    'backend\bot\historical_analytics.py',
    'backend\bot\intent_model.py',
    'backend\bot\repository.py',
    'backend\bot\service.py',
    'backend\bot\wasender.py',
    'backend\bot\model\intent_apf3.json',
    'backend\dashboard\index.html',
    'backend\dashboard\dashboard.css',
    'backend\dashboard\dashboard.js'
)

if (-not (Test-Path -LiteralPath (Join-Path $botRoot 'backend\.env'))) {
    throw 'No se encontro la instalacion existente de DadTvBot.'
}
$service = Get-Service -Name $serviceName
$wasRunning = $service.Status -eq 'Running'
$backupRoot = Join-Path $botRoot ('backup-proy-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
$existing = @()
$newFiles = @()
foreach ($relativePath in $files) {
    $source = Join-Path $sourceRoot $relativePath
    $target = Join-Path $botRoot $relativePath
    if (-not (Test-Path -LiteralPath $source)) { throw "Falta en el paquete: $relativePath" }
    if (Test-Path -LiteralPath $target) {
        $backup = Join-Path $backupRoot $relativePath
        New-Item -ItemType Directory -Path (Split-Path -Parent $backup) -Force | Out-Null
        Copy-Item -LiteralPath $target -Destination $backup
        $existing += $relativePath
    } else {
        $newFiles += $relativePath
    }
}

try {
    if ($wasRunning) {
        Stop-Service -Name $serviceName -Force
        (Get-Service -Name $serviceName).WaitForStatus('Stopped', [TimeSpan]::FromSeconds(30))
    }
    foreach ($relativePath in $files) {
        $source = Join-Path $sourceRoot $relativePath
        $target = Join-Path $botRoot $relativePath
        New-Item -ItemType Directory -Path (Split-Path -Parent $target) -Force | Out-Null
        Copy-Item -LiteralPath $source -Destination $target -Force
        if ((Get-FileHash -LiteralPath $source).Hash -ne (Get-FileHash -LiteralPath $target).Hash) {
            throw "La copia no coincide: $relativePath"
        }
    }
    if ($wasRunning) {
        Start-Service -Name $serviceName
        $ready = $false
        for ($attempt = 0; $attempt -lt 30; $attempt++) {
            Start-Sleep -Seconds 1
            try {
                $health = Invoke-RestMethod 'http://127.0.0.1:8000/health' -TimeoutSec 2
                if ($health.ok -eq $true) { $ready = $true; break }
            } catch { }
        }
        if (-not $ready) { throw 'DadTvBot no respondio en /health.' }
        Write-Host "PROY instalado; /health OK; configuracion y SQLite conservados. Respaldo: $backupRoot"
    } else {
        Write-Host "PROY instalado; DadTvBot sigue Stopped. Configuracion y SQLite conservados. Respaldo: $backupRoot"
    }
} catch {
    Stop-Service -Name $serviceName -ErrorAction SilentlyContinue
    foreach ($relativePath in $existing) {
        Copy-Item -LiteralPath (Join-Path $backupRoot $relativePath) `
            -Destination (Join-Path $botRoot $relativePath) -Force
    }
    foreach ($relativePath in $newFiles) {
        $target = Join-Path $botRoot $relativePath
        if (Test-Path -LiteralPath $target -PathType Leaf) {
            Remove-Item -LiteralPath $target -Force
        }
    }
    if ($wasRunning) { Start-Service -Name $serviceName -ErrorAction SilentlyContinue }
    throw
}

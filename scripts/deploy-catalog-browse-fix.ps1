$ErrorActionPreference = 'Stop'
$botRoot = 'C:\DadTvPlay-Pilot'
$serviceName = 'DadTvBot'
$sourceRoot = Split-Path -Parent $PSScriptRoot
$relativePath = 'backend\bot\engine.py'
$source = Join-Path $sourceRoot $relativePath
$target = Join-Path $botRoot $relativePath

if (-not (Test-Path -LiteralPath $source) -or -not (Test-Path -LiteralPath $target)) {
    throw 'Falta engine.py en el paquete o en la instalacion de la VM.'
}
if (-not (Test-Path -LiteralPath (Join-Path $botRoot 'backend\.env'))) {
    throw 'Falta backend\.env en la instalacion de la VM.'
}

$backupRoot = Join-Path $botRoot ('backup-catalog-browse-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
New-Item -ItemType Directory -Path (Join-Path $backupRoot 'backend\bot') -Force | Out-Null
$backup = Join-Path $backupRoot $relativePath
Copy-Item -LiteralPath $target -Destination $backup

try {
    if ((Get-Service -Name $serviceName).Status -ne 'Stopped') {
        Stop-Service -Name $serviceName -Force
        (Get-Service -Name $serviceName).WaitForStatus('Stopped', [TimeSpan]::FromSeconds(20))
    }
    Copy-Item -LiteralPath $source -Destination $target -Force
    if ((Get-FileHash -LiteralPath $source).Hash -ne (Get-FileHash -LiteralPath $target).Hash) {
        throw 'La copia de engine.py no coincide.'
    }
    Start-Service -Name $serviceName
    $ready = $false
    for ($attempt = 0; $attempt -lt 40; $attempt++) {
        Start-Sleep -Seconds 1
        try {
            $health = Invoke-RestMethod 'http://127.0.0.1:8000/health' -TimeoutSec 2
            if ($health.ok -eq $true -and $health.mode -eq 'live') { $ready = $true; break }
        } catch { }
    }
    if (-not $ready) { throw 'El servicio no respondio en /health tras la actualizacion.' }
    Write-Host "Consulta de plataformas corregida; DadTvBot Running; /health OK. Respaldo: $backupRoot"
} catch {
    Stop-Service -Name $serviceName -ErrorAction SilentlyContinue
    Copy-Item -LiteralPath $backup -Destination $target -Force
    Start-Service -Name $serviceName -ErrorAction SilentlyContinue
    throw
}

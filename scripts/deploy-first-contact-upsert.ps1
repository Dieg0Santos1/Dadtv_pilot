$ErrorActionPreference = 'Stop'
$botRoot = 'C:\DadTvPlay-Pilot'
$serviceName = 'DadTvBot'
$sourceRoot = Split-Path -Parent $PSScriptRoot
$relativePaths = @('backend\main.py', 'backend\bot\wasender.py')

if ((Get-Service -Name $serviceName).Status -ne 'Stopped') {
    throw 'DadTvBot debe permanecer detenido para esta actualizacion.'
}
if (-not (Test-Path -LiteralPath (Join-Path $botRoot 'backend\.env'))) {
    throw 'Falta la instalacion del bot en la VM.'
}

$backupRoot = Join-Path $botRoot ('backup-first-contact-upsert-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
New-Item -ItemType Directory -Path $backupRoot -Force | Out-Null
foreach ($relativePath in $relativePaths) {
    $source = Join-Path $sourceRoot $relativePath
    $target = Join-Path $botRoot $relativePath
    if (-not (Test-Path -LiteralPath $source) -or -not (Test-Path -LiteralPath $target)) {
        throw "Falta archivo: $relativePath"
    }
    $backup = Join-Path $backupRoot $relativePath
    New-Item -ItemType Directory -Path (Split-Path -Parent $backup) -Force | Out-Null
    Copy-Item -LiteralPath $target -Destination $backup
}

try {
    foreach ($relativePath in $relativePaths) {
        $source = Join-Path $sourceRoot $relativePath
        $target = Join-Path $botRoot $relativePath
        Copy-Item -LiteralPath $source -Destination $target -Force
        if ((Get-FileHash -LiteralPath $source).Hash -ne (Get-FileHash -LiteralPath $target).Hash) {
            throw "La copia no coincide: $relativePath"
        }
    }
    if ((Get-Service -Name $serviceName).Status -ne 'Stopped') {
        throw 'El servicio cambio de estado durante la actualizacion.'
    }
    Write-Host "Recepcion de primer contacto actualizada; DadTvBot sigue Stopped. Respaldo: $backupRoot"
} catch {
    foreach ($relativePath in $relativePaths) {
        $backup = Join-Path $backupRoot $relativePath
        if (Test-Path -LiteralPath $backup) {
            Copy-Item -LiteralPath $backup -Destination (Join-Path $botRoot $relativePath) -Force
        }
    }
    throw
}

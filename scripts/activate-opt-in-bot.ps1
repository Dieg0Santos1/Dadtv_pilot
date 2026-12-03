$ErrorActionPreference = 'Stop'
$serviceName = 'DadTvBot'
$dashboardName = 'DadTvDashboard'
$botRoot = 'C:\DadTvPlay-Pilot'
$backend = Join-Path $botRoot 'backend'
$envPath = Join-Path $backend '.env'
$python = Join-Path $botRoot '.venv\Scripts\python.exe'
$sourceRoot = Split-Path -Parent $PSScriptRoot
$files = @(
    'backend\main.py',
    'backend\bot\repository.py',
    'backend\bot\service.py',
    'backend\bot\settings.py',
    'scripts\pause-all-opt-in-chats.py'
)
foreach ($path in @($envPath, $python)) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { throw "Falta $path" }
}
$service = Get-Service -Name $serviceName
$dashboard = Get-Service -Name $dashboardName -ErrorAction SilentlyContinue
$dashboardWasRunning = $dashboard -and $dashboard.Status -eq 'Running'
$backupRoot = Join-Path $botRoot ('backup-opt-in-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
$envBackup = Join-Path $backupRoot 'backend\.env'
New-Item -ItemType Directory -Path (Split-Path -Parent $envBackup) -Force | Out-Null
Copy-Item -LiteralPath $envPath -Destination $envBackup
$originalEnv = [IO.File]::ReadAllText($envPath)
$updatedEnv = $originalEnv
function Set-EnvValue([string]$name, [string]$value) {
    $pattern = '(?m)^' + [regex]::Escape($name) + '=[^\r\n]*'
    if ([regex]::IsMatch($script:updatedEnv, $pattern)) {
        $script:updatedEnv = [regex]::Replace($script:updatedEnv, $pattern, "$name=$value")
    } else {
        $script:updatedEnv = $script:updatedEnv.TrimEnd("`r", "`n") + "`r`n$name=$value`r`n"
    }
}
Set-EnvValue 'BOT_DEFAULT_PAUSED' 'true'
Set-EnvValue 'BOT_TEST_CONTACTS_ONLY' 'false'
Set-EnvValue 'BOT_SEND_ENABLED' 'true'
$existing = @()
$newFiles = @()
try {
    foreach ($relativePath in $files) {
        $source = Join-Path $sourceRoot $relativePath
        if (-not (Test-Path -LiteralPath $source -PathType Leaf)) { throw "Falta en el repo: $relativePath" }
        $target = Join-Path $botRoot $relativePath
        if (Test-Path -LiteralPath $target -PathType Leaf) {
            $backup = Join-Path $backupRoot $relativePath
            New-Item -ItemType Directory -Path (Split-Path -Parent $backup) -Force | Out-Null
            Copy-Item -LiteralPath $target -Destination $backup
            $existing += $relativePath
        } else {
            $newFiles += $relativePath
        }
    }
    if ($service.Status -eq 'Running') {
        Stop-Service -Name $serviceName -Force
        $service.WaitForStatus('Stopped', [TimeSpan]::FromSeconds(30))
    }
    if ($dashboardWasRunning) {
        Stop-Service -Name $dashboardName -Force
        (Get-Service -Name $dashboardName).WaitForStatus('Stopped', [TimeSpan]::FromSeconds(30))
    }
    foreach ($relativePath in $files) {
        $source = Join-Path $sourceRoot $relativePath
        $target = Join-Path $botRoot $relativePath
        New-Item -ItemType Directory -Path (Split-Path -Parent $target) -Force | Out-Null
        Copy-Item -LiteralPath $source -Destination $target -Force
        if ((Get-FileHash $source).Hash -ne (Get-FileHash $target).Hash) { throw "Copia no coincide: $relativePath" }
    }
    [IO.File]::WriteAllText($envPath, $updatedEnv, [Text.UTF8Encoding]::new($false))
    Push-Location $backend
    try {
        & $python (Join-Path $botRoot 'scripts\pause-all-opt-in-chats.py') $backend
        if ($LASTEXITCODE -ne 0) { throw 'No se pudieron pausar las conversaciones existentes.' }
    } finally { Pop-Location }
    Start-Service -Name $serviceName
    $ready = $false
    for ($attempt = 0; $attempt -lt 30; $attempt++) {
        Start-Sleep -Seconds 1
        try {
            $health = Invoke-RestMethod 'http://127.0.0.1:8000/health' -TimeoutSec 2
            if ($health.ok -and $health.mode -eq 'live' -and $health.default_paused) { $ready = $true; break }
        } catch { }
    }
    if (-not $ready) { throw 'El bot no confirmó /health live con pausa predeterminada.' }
    Write-Host "DadTvBot activo; todos los chats pausados hasta `bot on`; BOT_SEND_ENABLED=true; configuración comercial conservada. Respaldo: $backupRoot"
} catch {
    Stop-Service -Name $serviceName -ErrorAction SilentlyContinue
    [IO.File]::WriteAllText($envPath, $originalEnv, [Text.UTF8Encoding]::new($false))
    foreach ($relativePath in $existing) {
        Copy-Item -LiteralPath (Join-Path $backupRoot $relativePath) -Destination (Join-Path $botRoot $relativePath) -Force
    }
    foreach ($relativePath in $newFiles) {
        $target = Join-Path $botRoot $relativePath
        if (Test-Path -LiteralPath $target -PathType Leaf) { Remove-Item -LiteralPath $target -Force }
    }
    if ($service.Status -eq 'Running') { Start-Service -Name $serviceName -ErrorAction SilentlyContinue }
    if ($dashboardWasRunning) { Start-Service -Name $dashboardName -ErrorAction SilentlyContinue }
    throw
}

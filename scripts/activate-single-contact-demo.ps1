param(
    [Parameter(Mandatory=$true)]
    [ValidatePattern('^[1-9][0-9]{7,14}$')]
    [string]$OnlyPhone
)
$ErrorActionPreference = 'Stop'
$root = 'C:\DadTvPlay-Pilot'
$backend = Join-Path $root 'backend'
$envPath = Join-Path $backend '.env'
$python = Join-Path $root '.venv\Scripts\python.exe'

if ((Get-Service -Name DadTvBot).Status -ne 'Stopped') {
    throw 'Deten DadTvBot antes de preparar la prueba limitada.'
}
if ((Get-Service -Name DadTvDashboard).Status -ne 'Running') {
    throw 'DadTvDashboard debe estar activo antes de cambiar al bot.'
}
foreach ($path in @($envPath, $python)) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { throw "Falta $path" }
}

$backup = Join-Path $backend ('.env.backup-single-contact-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
Copy-Item -LiteralPath $envPath -Destination $backup
$text = [IO.File]::ReadAllText($envPath)
function Set-EnvValue([string]$name, [string]$value) {
    $script:text = $script:text.TrimEnd("`r", "`n") + "`r`n"
    $pattern = '(?m)^' + [regex]::Escape($name) + '=.*\r?\n'
    if ([regex]::IsMatch($script:text, $pattern)) {
        $script:text = [regex]::Replace($script:text, $pattern, "$name=$value`r`n")
    } else {
        $script:text += "$name=$value`r`n"
    }
}
Set-EnvValue 'BOT_MODE' 'live'
Set-EnvValue 'BOT_TEST_CONTACTS_ONLY' 'true'
Set-EnvValue 'BOT_ALLOWED_PHONES' $OnlyPhone
Set-EnvValue 'BOT_SEND_ENABLED' 'true'
Set-EnvValue 'BOT_COMMERCE_ENABLED' 'false'
Set-EnvValue 'BOT_RENEWAL_ENABLED' 'false'
Set-EnvValue 'BOT_WHATSAPP_RECHARGE_ENABLED' 'false'
Set-EnvValue 'SUPPORT_ALERT_PHONE' ''

try {
    [IO.File]::WriteAllText($envPath, $text, [Text.UTF8Encoding]::new($false))
    Push-Location $backend
    try {
        $env:PROY_DEMO_PHONE = $OnlyPhone
        & $python -c 'import os; from dotenv import load_dotenv; load_dotenv(".env", override=True); from bot.settings import Settings; s=Settings.from_env(); s.validate(); assert s.mode=="live" and s.test_contacts_only and s.allowed_phones==(os.environ["PROY_DEMO_PHONE"],) and s.send_enabled and not s.commerce_enabled and not s.renewal_enabled and not s.whatsapp_recharge_enabled'
        if ($LASTEXITCODE -ne 0) { throw 'La configuracion restringida no paso la validacion.' }
    } finally { Remove-Item Env:PROY_DEMO_PHONE -ErrorAction SilentlyContinue; Pop-Location }
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'switch-to-live-demo.ps1')
    if ($LASTEXITCODE -ne 0) { throw 'No se pudo activar la prueba limitada.' }
    $tokenMatch = [regex]::Match($text, '(?m)^ADMIN_API_TOKEN=(.*)$')
    if (-not $tokenMatch.Success) { throw 'No se encontro ADMIN_API_TOKEN para verificar el estado.' }
    $token = $tokenMatch.Groups[1].Value.Trim().Trim('"', "'")
    $status = Invoke-RestMethod 'http://127.0.0.1:8000/admin/status' -Headers @{Authorization="Bearer $token"} -TimeoutSec 10
    if ($status.test_contacts_only -ne $true -or $status.allowed_contact_count -ne 1 -or $status.mode -ne 'live') {
        throw 'El bot no confirmo la restriccion a un contacto.'
    }
    Write-Host "Bot activo solo para el contacto de prueba; comercio y recargas desactivados; /health live. Respaldo: $backup"
} catch {
    Copy-Item -LiteralPath $backup -Destination $envPath -Force
    try {
        powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'switch-to-paused-dashboard.ps1') | Out-Null
    } catch { }
    throw
}

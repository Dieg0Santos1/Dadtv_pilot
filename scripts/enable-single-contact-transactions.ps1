param(
    [Parameter(Mandatory=$true)]
    [ValidatePattern('^[1-9][0-9]{7,14}$')]
    [string]$OnlyPhone
)
$ErrorActionPreference = 'Stop'
$backend = 'C:\DadTvPlay-Pilot\backend'
$envPath = Join-Path $backend '.env'
$python = 'C:\DadTvPlay-Pilot\.venv\Scripts\python.exe'
if ((Get-Service DadTvBot).Status -ne 'Running') { throw 'DadTvBot debe estar Running antes de esta actualizacion.' }
$backup = $envPath + '.backup-transactions-' + (Get-Date -Format 'yyyyMMdd-HHmmss')
Copy-Item -LiteralPath $envPath -Destination $backup
$text = [IO.File]::ReadAllText($envPath)
$changes = @{
    BOT_MODE='live'; BOT_TEST_CONTACTS_ONLY='true'; BOT_ALLOWED_PHONES=$OnlyPhone;
    BOT_SEND_ENABLED='true'; BOT_COMMERCE_ENABLED='true'; BOT_RENEWAL_ENABLED='true';
    BOT_WHATSAPP_RECHARGE_ENABLED='true'; SUPPORT_ALERT_PHONE=''
}
foreach ($name in $changes.Keys) {
    $text = $text.TrimEnd("`r", "`n") + "`r`n"
    $pattern = '(?m)^' + [regex]::Escape($name) + '=.*\r?\n'
    $line = "$name=$($changes[$name])`r`n"
    if ([regex]::IsMatch($text, $pattern)) { $text = [regex]::Replace($text, $pattern, $line) }
    else { $text += $line }
}
try {
    Stop-Service DadTvBot
    (Get-Service DadTvBot).WaitForStatus('Stopped', [TimeSpan]::FromSeconds(30))
    [IO.File]::WriteAllText($envPath, $text, [Text.UTF8Encoding]::new($false))
    Push-Location $backend
    try {
        $env:PROY_DEMO_PHONE = $OnlyPhone
        & $python (Join-Path $PSScriptRoot 'validate-transaction-test.py') $backend
        if ($LASTEXITCODE -ne 0) { throw 'La configuracion no paso la validacion.' }
    } finally { Remove-Item Env:PROY_DEMO_PHONE -ErrorAction SilentlyContinue; Pop-Location }
    $m = [regex]::Match($text, '(?m)^ADMIN_API_TOKEN=(.*)$')
    if (-not $m.Success) { throw 'Falta el token administrativo local.' }
    $token = $m.Groups[1].Value.Trim().Trim('"', "'")
    $headers = @{ Authorization="Bearer $token" }
    Start-Service DadTvBot
    $ready = $false
    for ($i=0; $i -lt 30; $i++) {
        Start-Sleep -Seconds 1
        try {
            $s = Invoke-RestMethod 'http://127.0.0.1:8000/admin/status' -Headers $headers -TimeoutSec 2
            if ($s.mode -eq 'live' -and $s.commerce_enabled -eq $true -and $s.send_enabled -eq $true -and $s.test_contacts_only -eq $true -and $s.allowed_contact_count -eq 1) { $ready=$true; break }
        } catch { }
    }
    if (-not $ready) { throw 'El servicio no confirmo el modo restringido con compras activadas.' }
    $body = @{phone=$OnlyPhone;paused=$false} | ConvertTo-Json
    $resume = Invoke-RestMethod 'http://127.0.0.1:8000/admin/conversations/pause' -Method Post -Headers $headers -ContentType 'application/json' -Body $body -TimeoutSec 10
    if ($resume.ok -ne $true -or $resume.paused -ne $false) { throw 'No se pudo reanudar el contacto de prueba.' }
    Write-Host "Compras, recargas y renovaciones habilitadas solo para el contacto de prueba; chat reanudado; /health OK. Respaldo: $backup"
} catch {
    Stop-Service DadTvBot -ErrorAction SilentlyContinue
    (Get-Service DadTvBot).WaitForStatus('Stopped', [TimeSpan]::FromSeconds(30))
    Copy-Item -LiteralPath $backup -Destination $envPath -Force
    Start-Service DadTvBot
    throw
}

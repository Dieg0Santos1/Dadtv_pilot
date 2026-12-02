$ErrorActionPreference = 'Stop'
$botName = 'DadTvBot'
$dashboardName = 'DadTvDashboard'
$bot = Get-Service -Name $botName
$dashboard = Get-Service -Name $dashboardName
if ($bot.Status -ne 'Stopped') {
    throw 'DadTvBot ya esta activo; no se cambiaron servicios.'
}
$dashboardWasRunning = $dashboard.Status -eq 'Running'
if (-not $dashboardWasRunning) {
    throw 'DadTvDashboard no esta activo; revisa el estado antes de cambiar.'
}

try {
    Stop-Service -Name $dashboardName
    (Get-Service -Name $dashboardName).WaitForStatus('Stopped', [TimeSpan]::FromSeconds(30))
    if (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue) {
        throw 'El puerto 8000 sigue ocupado despues de detener el panel.'
    }
    Start-Service -Name $botName
    $ready = $false
    for ($attempt = 0; $attempt -lt 30; $attempt++) {
        Start-Sleep -Seconds 1
        try {
            $health = Invoke-RestMethod 'http://127.0.0.1:8000/health' -TimeoutSec 2
            if ($health.ok -eq $true -and $health.mode -eq 'live') {
                $ready = $true
                break
            }
        } catch { }
    }
    if (-not $ready) { throw 'DadTvBot no respondio en modo live.' }
    Set-Service -Name $dashboardName -StartupType Manual
    Set-Service -Name $botName -StartupType Manual
    Write-Host 'Demo en vivo: DadTvBot Running; DadTvDashboard Stopped; /health live. Comprueba el acceso desde otra red antes de probar WhatsApp.'
} catch {
    Stop-Service -Name $botName -ErrorAction SilentlyContinue
    if ($dashboardWasRunning) {
        Start-Service -Name $dashboardName -ErrorAction SilentlyContinue
    }
    throw
}

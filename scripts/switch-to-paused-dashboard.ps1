$ErrorActionPreference = 'Stop'
$botName = 'DadTvBot'
$dashboardName = 'DadTvDashboard'
$bot = Get-Service -Name $botName
$dashboard = Get-Service -Name $dashboardName
if ($bot.Status -eq 'Running') {
    Stop-Service -Name $botName
    (Get-Service -Name $botName).WaitForStatus('Stopped', [TimeSpan]::FromSeconds(30))
}
Set-Service -Name $botName -StartupType Manual
if ($dashboard.Status -ne 'Running') {
    if (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue) {
        throw 'El puerto 8000 sigue ocupado; DadTvBot esta detenido. Revisa el proceso antes de iniciar el panel.'
    }
    Start-Service -Name $dashboardName
}
$ready = $false
for ($attempt = 0; $attempt -lt 30; $attempt++) {
    Start-Sleep -Seconds 1
    try {
        $health = Invoke-RestMethod 'http://127.0.0.1:8000/health' -TimeoutSec 2
        if ($health.ok -eq $true -and $health.mode -eq 'dashboard_only' -and $health.bot_active -eq $false) {
            $ready = $true
            break
        }
    } catch { }
}
if (-not $ready) { throw 'El panel no respondio en modo dashboard_only. DadTvBot permanece detenido.' }
Set-Service -Name $dashboardName -StartupType Automatic
Write-Host 'Bot pausado: DadTvBot Stopped; DadTvDashboard Running; /health dashboard_only.'

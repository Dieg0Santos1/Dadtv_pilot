param([Parameter(Mandatory=$true)][string]$BackupPath)
$ErrorActionPreference = 'Stop'
$backend = 'C:\DadTvPlay-Pilot\backend'
$target = Join-Path $backend '.env'
$resolved = [IO.Path]::GetFullPath($BackupPath)
$expectedParent = [IO.Path]::GetFullPath($backend).TrimEnd('\') + '\'
if (-not $resolved.StartsWith($expectedParent, [StringComparison]::OrdinalIgnoreCase) -or
    -not [IO.Path]::GetFileName($resolved).StartsWith('.env.backup-single-contact-')) {
    throw 'El respaldo debe ser uno de los creados en la carpeta backend de DadTvPlay-Pilot.'
}
if ((Get-Service -Name DadTvBot).Status -ne 'Stopped') {
    throw 'Deten DadTvBot antes de restaurar la configuracion.'
}
if (-not (Test-Path -LiteralPath $resolved -PathType Leaf)) { throw 'No existe el respaldo indicado.' }
Copy-Item -LiteralPath $resolved -Destination $target -Force
Write-Host 'Configuracion original restaurada; DadTvBot permanece Stopped.'

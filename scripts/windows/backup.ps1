param([string]$InstallDir)
. "$PSScriptRoot\_common.ps1"
Invoke-Native (Get-VenvPython (Resolve-InstallDir $InstallDir)) @('-m', 'revenue_os', 'backup')
Write-Host "Backups are in $(Join-Path (Get-DataDir) 'backups'). Copy them to another drive as well."

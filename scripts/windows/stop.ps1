param([string]$InstallDir)
. "$PSScriptRoot\_common.ps1"
Stop-Backend (Resolve-InstallDir $InstallDir)
Write-Host "Stopped. Start it again with start.ps1$(if (Get-BackendTask) { ', or by signing in to Windows again' })."

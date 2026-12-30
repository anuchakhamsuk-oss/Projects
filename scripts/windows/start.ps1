param([string]$InstallDir)
. "$PSScriptRoot\_common.ps1"
Start-Backend (Resolve-InstallDir $InstallDir)

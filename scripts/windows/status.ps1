# Exit code 0 when the backend is healthy, 1 when it is not.
param([string]$InstallDir)
. "$PSScriptRoot\_common.ps1"
$InstallDir = Resolve-InstallDir $InstallDir
$h = Get-Health
$task = Get-BackendTask
if ($h) { Write-Host "Backend:  healthy, version $($h.version), http://127.0.0.1:$(Get-Port)/" } else { Write-Host 'Backend:  not running' }
Write-Host "Startup:  $(if ($task) { "registered, task state $($task.State)" } else { 'not registered' })"
Write-Host "Program:  $InstallDir$(if (-not (Test-Path -LiteralPath (Join-Path $InstallDir $MarkerName))) { ' (not installed)' })"
Write-Host "Data:     $(Get-DataDir)"
if ($h) { exit 0 } else { exit 1 }

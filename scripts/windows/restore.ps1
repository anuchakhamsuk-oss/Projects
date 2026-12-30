# -File takes a path, or just the name of a file in the backups folder.
param([string]$File, [switch]$Force, [string]$InstallDir)
. "$PSScriptRoot\_common.ps1"
$InstallDir = Resolve-InstallDir $InstallDir
$python = Get-VenvPython $InstallDir
$backups = Join-Path (Get-DataDir) 'backups'
if (-not $File) {
    Write-Host "Choose a backup and run: restore.ps1 -File <name>`nBackups in ${backups}:"
    if (Test-Path -LiteralPath $backups) {
        Get-ChildItem -LiteralPath $backups -Filter *.db | Sort-Object LastWriteTime -Descending | Select-Object LastWriteTime, Name | Out-Host
    }
    exit 1
}
if (-not (Test-Path -LiteralPath $File -PathType Leaf)) { $File = Join-Path $backups $File }
if (-not (Test-Path -LiteralPath $File -PathType Leaf)) { throw "Backup not found: $File" }
$File = (Resolve-Path -LiteralPath $File).ProviderPath
if (-not $Force) {
    Write-Host "This replaces the current data with: $File"
    if ((Read-Host 'Type YES to continue') -cne 'YES') { Write-Host 'Cancelled. Nothing was changed.'; exit 1 }
}
$wasRunning = [bool](Get-Health)
Stop-Backend $InstallDir
# The backend checks the file and saves the current data to the backups folder before it replaces anything.
try { Invoke-Native $python @('-m', 'revenue_os', 'restore', $File) }
finally { if ($wasRunning) { Start-Backend $InstallDir } }
if (-not $wasRunning) { Write-Host 'Revenue OS was not running, so it was left stopped. Run start.ps1 to open it.' }

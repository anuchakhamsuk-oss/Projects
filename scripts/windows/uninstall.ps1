# Removes the program and keeps your data. -RemoveData also deletes the data, after a typed confirmation.
param([string]$InstallDir, [switch]$RemoveData)
. "$PSScriptRoot\_common.ps1"
$InstallDir = Resolve-InstallDir $InstallDir
$marker = Join-Path $InstallDir $MarkerName
if (-not (Test-Path -LiteralPath $marker)) { throw "No Revenue OS install was found in $InstallDir." }
$dataDir = Get-DataDir

if ($RemoveData) {
    # A custom data folder may hold other files, so only a folder that is clearly ours is ever deleted.
    if ((Split-Path -Leaf $dataDir) -notmatch '^revenue-?os$') { throw "The data folder has a custom name. Uninstall without -RemoveData and delete it yourself: $dataDir" }
    Write-Host "This permanently deletes ALL Revenue OS data, including its backups: $dataDir"
    if ((Read-Host 'Type DELETE to confirm') -cne 'DELETE') { Write-Host 'Cancelled. Nothing was changed.'; exit 1 }
}

if (Test-Path -LiteralPath (Join-Path $InstallDir 'venv\Lib\site-packages\revenue_os')) { Stop-Backend $InstallDir }
& "$PSScriptRoot\unregister-startup.ps1"
$shortcut = Join-Path ([Environment]::GetFolderPath('Programs')) 'Revenue OS Dashboard.lnk'
if (Test-Path -LiteralPath $shortcut) { Remove-Item -LiteralPath $shortcut }

# Leave the folder in case this script or its caller is inside it; Windows will not delete a current directory.
Set-Location ([IO.Path]::GetTempPath())
# The marker goes last so that an interrupted uninstall can be run again.
foreach ($item in 'venv', 'revenue-os.ico', 'scripts', $MarkerName) {
    $path = Join-Path $InstallDir $item
    if (Test-Path -LiteralPath $path) { Remove-Item -LiteralPath $path -Recurse -Force }
}
if (-not @(Get-ChildItem -LiteralPath $InstallDir -Force)) { Remove-Item -LiteralPath $InstallDir }

if ($RemoveData) {
    if (Test-Path -LiteralPath $dataDir) { Remove-Item -LiteralPath $dataDir -Recurse -Force }
    Write-Host 'Uninstalled. All data was deleted. Saved keys, if any, remain in Windows Credential Manager.'
} else {
    Write-Host "Uninstalled. Your data is still in $dataDir"
}

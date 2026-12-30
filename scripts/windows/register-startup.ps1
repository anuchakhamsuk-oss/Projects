# Default: start when the current user signs in; no administrator rights needed.
# -AtStartup: start with Windows, before sign-in. Needs an elevated PowerShell. That session type (S4U) cannot
# read Windows Credential Manager, so features that need a saved key or token do not work in it.
param([string]$InstallDir, [switch]$AtStartup)
. "$PSScriptRoot\_common.ps1"
$InstallDir = Resolve-InstallDir $InstallDir
$pythonw = Get-VenvPython $InstallDir -Windowless
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$user = $identity.Name

if ($AtStartup) {
    if (-not ([Security.Principal.WindowsPrincipal]$identity).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        throw '-AtStartup needs PowerShell opened with "Run as administrator", signed in as the same user.'
    }
    $trigger = New-ScheduledTaskTrigger -AtStartup
    $logon = 'S4U'
} else {
    $trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
    $logon = 'Interactive'
}
$action = New-ScheduledTaskAction -Execute $pythonw -Argument '-m revenue_os supervise' -WorkingDirectory $InstallDir
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType $logon -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
    -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 5 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName $TaskName -TaskPath '\' -Action $action -Trigger $trigger -Principal $principal `
    -Settings $settings -Description 'Runs the Revenue OS backend in the background.' -Force | Out-Null
Write-Host "Registered the scheduled task '$TaskName' ($(if ($AtStartup) { 'at Windows startup' } else { 'at sign-in' }))."

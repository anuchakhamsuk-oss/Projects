. "$PSScriptRoot\_common.ps1"
if (Get-BackendTask) {
    Unregister-ScheduledTask -TaskName $TaskName -TaskPath '\' -Confirm:$false
    Write-Host "Removed the scheduled task '$TaskName'."
} else {
    Write-Host "The scheduled task '$TaskName' is not registered."
}

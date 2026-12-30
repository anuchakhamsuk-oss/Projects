# -FromShortcut shows failures in a message box because the shortcut has no visible console.
param([string]$InstallDir, [switch]$FromShortcut)
. "$PSScriptRoot\_common.ps1"

function Get-DesktopApp {
    $key = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\Revenue OS'
    $dirs = @((Join-Path $env:LOCALAPPDATA 'Revenue OS'))
    if (Test-Path -LiteralPath $key) {
        $location = (Get-Item -LiteralPath $key).GetValue('InstallLocation')
        if ($location) { $dirs = @($location.Trim('"')) + $dirs }
    }
    foreach ($d in $dirs) {
        $exe = Join-Path $d 'revenue-os-desktop.exe'
        if (Test-Path -LiteralPath $exe) { return $exe }
    }
    return $null
}

try {
    Start-Backend (Resolve-InstallDir $InstallDir)
    $app = Get-DesktopApp
    # The desktop app only ever connects to the default port.
    if ($app -and (Get-Port) -eq 8765) { Start-Process -FilePath $app } else { Start-Process "http://127.0.0.1:$(Get-Port)/" }
} catch {
    if (-not $FromShortcut) { throw }
    Add-Type -AssemblyName System.Windows.Forms
    $text = "เปิด Revenue OS ไม่สำเร็จ`nดูสาเหตุในโฟลเดอร์ $(Join-Path (Get-DataDir) 'logs')`n`nRevenue OS could not start.`n$_"
    [void][System.Windows.Forms.MessageBox]::Show($text, 'Revenue OS', 'OK', 'Error')
    exit 1
}

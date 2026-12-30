# Shared helpers, dot-sourced by the other scripts. Must stay compatible with Windows PowerShell 5.1.
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$env:PYTHONUTF8 = '1'

$TaskName = 'RevenueOS Backend'
$MarkerName = 'revenue-os-install.json'

function Resolve-InstallDir([string]$Path) {
    if ($Path) { return $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Path).TrimEnd('\') }
    # An installed copy of these scripts lives in <InstallDir>\scripts and must act on its own install.
    $parent = Split-Path -Parent $PSScriptRoot
    if (Test-Path -LiteralPath (Join-Path $parent $MarkerName)) { return $parent }
    return (Join-Path $env:LOCALAPPDATA 'Programs\RevenueOS')
}

function Get-DataDir {
    if ($env:REVENUE_OS_DATA_DIR) { return $env:REVENUE_OS_DATA_DIR.TrimEnd('\') }
    return (Join-Path $env:LOCALAPPDATA 'RevenueOS')
}

function Get-Port {
    if ($env:REVENUE_OS_PORT) { return [int]$env:REVENUE_OS_PORT }
    return 8765
}

function Get-VenvPython([string]$InstallDir, [switch]$Windowless) {
    $exe = if ($Windowless) { 'pythonw.exe' } else { 'python.exe' }
    $path = Join-Path $InstallDir "venv\Scripts\$exe"
    if (-not (Test-Path -LiteralPath $path)) { throw "Revenue OS is not installed in $InstallDir. Run install.ps1 first." }
    return $path
}

function Invoke-Native([string]$Exe, [string[]]$Arguments) {
    & $Exe @Arguments | Out-Host
    if ($LASTEXITCODE -ne 0) { throw "Command failed with exit code ${LASTEXITCODE}: $Exe $($Arguments -join ' ')" }
}

function Get-Health {
    try {
        $r = Invoke-RestMethod -UseBasicParsing -TimeoutSec 3 -Uri "http://127.0.0.1:$(Get-Port)/api/health"
        if ($r.app -eq 'revenue-os' -and $r.ok) { return $r }
    } catch {
        Write-Verbose "Health check: $_"
    }
    return $null
}

function Wait-Health([int]$Seconds) {
    $deadline = (Get-Date).AddSeconds($Seconds)
    do {
        $h = Get-Health
        if ($h) { return $h }
        Start-Sleep -Milliseconds 700
    } while ((Get-Date) -lt $deadline)
    return $null
}

function Get-BackendTask {
    return Get-ScheduledTask -TaskName $TaskName -TaskPath '\' -ErrorAction SilentlyContinue
}

# venv launchers start the base interpreter as a child, so match the command line, not only the image path.
function Get-BackendProcess([string]$InstallDir) {
    $venv = (Join-Path $InstallDir 'venv') + '\'
    Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" | Where-Object {
        $_.CommandLine -and $_.CommandLine.IndexOf($venv, [StringComparison]::OrdinalIgnoreCase) -ge 0 -and
        $_.CommandLine -match '-m\s+"?revenue_os'
    }
}

function Start-Backend([string]$InstallDir) {
    $h = Get-Health
    if ($h) { Write-Host "Already running (version $($h.version))."; return }
    $pythonw = Get-VenvPython $InstallDir -Windowless
    $task = Get-BackendTask
    if ($task) {
        try { Start-ScheduledTask -TaskName $TaskName -TaskPath '\' } catch { Write-Warning "Could not run the scheduled task: $_" }
        $h = Wait-Health 10
    }
    # Without a task (or when it cannot run in this session) start the same command directly.
    if (-not $h -and -not @(Get-BackendProcess $InstallDir)) {
        if ($task) { Write-Warning 'The scheduled task did not start the backend. Starting it directly.' }
        Start-Process -FilePath $pythonw -ArgumentList '-m', 'revenue_os', 'supervise' -WorkingDirectory $InstallDir
    }
    if (-not $h) { $h = Wait-Health 90 }
    if (-not $h) {
        throw "The backend did not become healthy on port $(Get-Port). See the logs in $(Join-Path (Get-DataDir) 'logs')."
    }
    Write-Host "Running at http://127.0.0.1:$(Get-Port)/ (version $($h.version))."
}

function Stop-Backend([string]$InstallDir) {
    # A non-zero code means it did not stop in time; that case is handled below.
    & (Get-VenvPython $InstallDir) -m revenue_os stop | Out-Host
    $deadline = (Get-Date).AddSeconds(15)
    while (@(Get-BackendProcess $InstallDir) -and (Get-Date) -lt $deadline) { Start-Sleep -Milliseconds 500 }
    $left = @(Get-BackendProcess $InstallDir)
    if ($left) {
        Write-Warning 'The backend did not stop in time. Ending its processes.'
        foreach ($p in $left) { Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue }
        Start-Sleep -Seconds 2
    }
    if (Get-Health) { throw "Another copy of Revenue OS is still answering on port $(Get-Port). Close it and try again." }
}

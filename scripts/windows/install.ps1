# Installs or upgrades Revenue OS for the current user. Run it from the downloaded source folder.
param([string]$InstallDir, [switch]$NoStartup, [switch]$NoStart)
. "$PSScriptRoot\_common.ps1"

function Find-Python {
    # Stops the newer "py" install manager from downloading a runtime when none matches.
    $env:PYTHON_MANAGER_AUTOMATIC_INSTALL = 'false'
    # Under 'Stop', PowerShell 5.1 turns redirected native stderr into a terminating error.
    $ErrorActionPreference = 'Continue'
    # The path travels as base64: a Thai user name would otherwise be decoded with the wrong console code page.
    $probe = 'import sys, base64; print(sys.version_info[0]*100+sys.version_info[1], int(sys.maxsize > 2**32), base64.b64encode(sys.executable.encode()).decode(), sep=chr(124))'
    $candidates = @(@('py', '-3'), @('py', '-3.13'), @('py', '-3.12'), @('py', '-3.11'), @('python'), @('python3'))
    foreach ($c in $candidates) {
        if (-not (Get-Command $c[0] -CommandType Application -ErrorAction SilentlyContinue)) { continue }
        $prefix = @($c | Select-Object -Skip 1)
        $out = & $c[0] @prefix -c $probe 2>$null | Select-Object -Last 1
        if ($LASTEXITCODE -ne 0 -or -not $out) { continue }
        $version, $is64, $encoded = "$out".Split('|')
        $exe = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($encoded))
        if ([int]$version -lt 311 -or $is64 -ne '1') { continue }
        # Microsoft Store Python silently redirects writes under %LOCALAPPDATA%, which would hide the data folder.
        if ($exe -like '*\WindowsApps\*') { $script:sawStorePython = $true; continue }
        return $exe
    }
    return $null
}

function Test-VenvPython([string]$Path) {
    if (-not (Test-Path -LiteralPath $Path)) { return $false }
    $ErrorActionPreference = 'Continue'
    & $Path -c 'import sys, pip; sys.exit(sys.version_info < (3, 11))' 2>$null | Out-Null
    return ($LASTEXITCODE -eq 0)
}

function Test-WebBuildCurrent([string]$Repo) {
    $index = Join-Path $Repo 'backend\revenue_os\web\index.html'
    if (-not (Test-Path -LiteralPath $index)) { return $false }
    $built = (Get-Item -LiteralPath $index).LastWriteTimeUtc
    $sources = 'src', 'public', 'index.html', 'package-lock.json', 'vite.config.ts' | ForEach-Object { Join-Path $Repo "frontend\$_" } |
        Where-Object { Test-Path -LiteralPath $_ }
    return -not @(Get-ChildItem -LiteralPath $sources -Recurse -File | Where-Object { $_.LastWriteTimeUtc -gt $built })
}

function Build-Web([string]$Repo) {
    if (Test-WebBuildCurrent $Repo) { Write-Host 'Dashboard: already built.'; return }
    $node = Get-Command node -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    $major = 0
    if ($node) { $major = [int]((& $node.Source --version) -replace '^v(\d+).*$', '$1') }
    if ($major -lt 20) {
        if (Test-Path -LiteralPath (Join-Path $Repo 'backend\revenue_os\web\index.html')) {
            Write-Warning 'The dashboard build is older than its source and Node.js 20+ is missing. Installing the older dashboard.'
            return
        }
        throw "Node.js 20 or newer is needed to build the dashboard. Install it, open a new PowerShell window and run this again:`n  winget install -e --id OpenJS.NodeJS.LTS"
    }
    Write-Host 'Dashboard: building...'
    Push-Location (Join-Path $Repo 'frontend')
    try {
        # npm.cmd, because the execution policy can block npm.ps1.
        Invoke-Native 'npm.cmd' @('ci', '--no-audit', '--no-fund')
        Invoke-Native 'npm.cmd' @('run', 'build')
    } finally { Pop-Location }
}

function Copy-Tree([string]$From, [string]$To) {
    & robocopy.exe $From $To /MIR /XD __pycache__ /R:2 /W:1 /NFL /NDL /NJH /NJS /NP | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "Could not copy $From to $To (robocopy exit code $LASTEXITCODE)." }
    $global:LASTEXITCODE = 0
}

function New-DashboardShortcut([string]$InstallDir) {
    $link = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path ([Environment]::GetFolderPath('Programs')) 'Revenue OS Dashboard.lnk'))
    $link.TargetPath = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
    $link.Arguments = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$InstallDir\scripts\open-dashboard.ps1`" -FromShortcut"
    $link.WorkingDirectory = $InstallDir
    $link.IconLocation = "$InstallDir\revenue-os.ico"
    $link.WindowStyle = 7
    $link.Save()
}

if ([Environment]::OSVersion.Platform -ne 'Win32NT' -or -not [Environment]::Is64BitOperatingSystem) { throw 'Revenue OS needs 64-bit Windows 10 or 11.' }
$repo = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
if (-not (Test-Path -LiteralPath (Join-Path $repo 'backend\pyproject.toml'))) {
    throw 'Run scripts\windows\install.ps1 from the downloaded Revenue OS source folder, not from the installed copy.'
}
$InstallDir = Resolve-InstallDir $InstallDir
$dataDir = Get-DataDir
$marker = Join-Path $InstallDir $MarkerName
if ("$dataDir\" -like "$InstallDir\*" -or "$InstallDir\" -like "$dataDir\*") { throw "The program folder and the data folder must be separate: $InstallDir / $dataDir" }
if ((Test-Path -LiteralPath $InstallDir) -and -not (Test-Path -LiteralPath $marker) -and @(Get-ChildItem -LiteralPath $InstallDir -Force)) {
    throw "$InstallDir is not empty and is not a Revenue OS install. Choose another -InstallDir."
}

$script:sawStorePython = $false
$python = Find-Python
if (-not $python) {
    $why = if ($script:sawStorePython) { 'Only Python from the Microsoft Store was found; it hides the data folder, so the python.org build is needed.' } else { '64-bit Python 3.11 or newer was not found.' }
    throw "$why Install it, open a new PowerShell window and run this again:`n  winget install -e --id Python.Python.3.13"
}
Write-Host "Python:    $python"
if (Get-Command ffmpeg -CommandType Application -ErrorAction SilentlyContinue) { Write-Host 'ffmpeg:    found' } else {
    Write-Warning "ffmpeg was not found. Everything works except making and checking videos. To add it later, run this and sign out and in again:`n  winget install -e --id Gyan.FFmpeg"
}
Build-Web $repo

$venvPython = Join-Path $InstallDir 'venv\Scripts\python.exe'
$upgrade = Test-VenvPython $venvPython
$stage = Join-Path ([IO.Path]::GetTempPath()) "revenue-os-$([Guid]::NewGuid().ToString('N'))"
$stopped = $false
try {
    New-Item -ItemType Directory -Force -Path $InstallDir, $stage | Out-Null
    # Written first so that an interrupted install can be run again or uninstalled.
    if (-not (Test-Path -LiteralPath $marker)) { '{}' | Set-Content -LiteralPath $marker -Encoding ASCII }
    if (-not $upgrade) {
        Write-Host 'Creating the Python environment...'
        Invoke-Native $python @('-m', 'venv', '--clear', (Join-Path $InstallDir 'venv'))
    }
    # Everything that needs the network happens before the running version is stopped. Building from a clean
    # copy keeps stale files from an earlier build out of the package.
    Write-Host 'Downloading and preparing packages...'
    Copy-Tree (Join-Path $repo 'backend\revenue_os') (Join-Path $stage 'src\revenue_os')
    Copy-Item -LiteralPath (Join-Path $repo 'backend\pyproject.toml') -Destination (Join-Path $stage 'src')
    $wheels = Join-Path $stage 'wheels'
    $pip = @('-m', 'pip', '--disable-pip-version-check', '--quiet')
    Invoke-Native $venvPython ($pip + @('wheel', '--wheel-dir', $wheels, (Join-Path $stage 'src')))
    $appWheel = (Get-ChildItem -LiteralPath $wheels -Filter 'revenue_os-*.whl' | Select-Object -First 1).FullName

    $db = Join-Path $dataDir 'revenue_os.db'
    if ($upgrade -and (Test-Path -LiteralPath (Join-Path $InstallDir 'venv\Lib\site-packages\revenue_os'))) {
        Write-Host 'Stopping the current version...'
        Stop-Backend $InstallDir
        $stopped = $true
        if (Test-Path -LiteralPath $db) { Invoke-Native $venvPython @('-m', 'revenue_os', 'backup') }
    } elseif (Get-Health) {
        throw "Another copy of Revenue OS is already running on port $(Get-Port). Stop it first."
    } elseif (Test-Path -LiteralPath $db) {
        $copy = Join-Path $dataDir "backups\before-install-$(Get-Date -Format 'yyyyMMdd-HHmmss')"
        New-Item -ItemType Directory -Force -Path $copy | Out-Null
        Get-ChildItem -LiteralPath $dataDir -Filter 'revenue_os.db*' -File | Copy-Item -Destination $copy
        Write-Host "Existing data found and copied to $copy"
    }

    Write-Host 'Installing...'
    Invoke-Native $venvPython ($pip + @('install', '--no-index', '--find-links', $wheels, $appWheel))
    # The version number may be unchanged between two source downloads, so the app itself is always replaced.
    Invoke-Native $venvPython ($pip + @('install', '--no-index', '--no-deps', '--force-reinstall', $appWheel))
    Copy-Tree $PSScriptRoot (Join-Path $InstallDir 'scripts')
    Copy-Item -LiteralPath (Join-Path $repo 'frontend\src-tauri\icons\icon.ico') -Destination (Join-Path $InstallDir 'revenue-os.ico') -Force
    @{ installedAt = (Get-Date).ToString('o'); source = $repo } | ConvertTo-Json | Set-Content -LiteralPath $marker -Encoding UTF8
} catch {
    if ($stopped) {
        Write-Warning 'The upgrade failed. Trying to start the previous version again.'
        try { Start-Backend $InstallDir } catch { Write-Warning "$_" }
    }
    throw
} finally {
    Remove-Item -LiteralPath $stage -Recurse -Force -ErrorAction SilentlyContinue
}

if ($NoStartup) { & "$PSScriptRoot\unregister-startup.ps1" } else { & "$PSScriptRoot\register-startup.ps1" -InstallDir $InstallDir }
New-DashboardShortcut $InstallDir
if ($NoStart) { Write-Host 'Installed. Start it with start.ps1 or the Start menu.' } else {
    Start-Backend $InstallDir
    Write-Host "Installed. Open 'Revenue OS Dashboard' from the Start menu."
}

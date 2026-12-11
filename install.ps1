param(
    [switch]$NoPause
)

$ErrorActionPreference = 'Stop'
$exitCode = 0
$savedPythonPath = $env:PYTHONPATH
$savedPythonHome = $env:PYTHONHOME
Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue
Remove-Item Env:PYTHONHOME -ErrorAction SilentlyContinue

try {
    $projectRoot = $PSScriptRoot
    $venvPath = Join-Path $projectRoot '.venv'
    $venvPython = Join-Path $venvPath 'Scripts\python.exe'
    $basePython = $null

    $pathPython = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($pathPython) {
        $pathVersion = & $pathPython.Source -c "import sys; print('%d.%d' % sys.version_info[:2])"
        if ($LASTEXITCODE -eq 0 -and [version]::Parse($pathVersion.Trim()) -ge [version]'3.10') {
            $basePython = $pathPython.Source
        }
    }

    $launcher = Get-Command py.exe -ErrorAction SilentlyContinue
    if (-not $basePython -and $launcher) {
        $installedVersions = & $launcher.Source -0p
        $supportedVersions = foreach ($line in $installedVersions) {
            if ($line -match '^\s*-(\d+(?:\.\d+)?)(?:-\S+)?\s+') {
                $version = [version]::Parse($Matches[1])
                if ($version -ge [version]'3.10') {
                    $version
                }
            }
        }
        $selectedVersion = $supportedVersions | Sort-Object -Descending | Select-Object -First 1
        if ($selectedVersion) {
            $basePython = "-$($selectedVersion.Major).$($selectedVersion.Minor)"
        }
    }

    if (-not $basePython) {
        throw 'Python 3.10 or later was not found. Install it and rerun this script.'
    }

    $createVenv = -not (Test-Path $venvPython)
    if (-not $createVenv) {
        $existingVersion = & $venvPython -c "import sys; print('%d.%d' % sys.version_info[:2])"
        if ($LASTEXITCODE -ne 0 -or [version]::Parse($existingVersion.Trim()) -lt [version]'3.10') {
            Write-Host 'Replacing the existing virtual environment because it uses an unsupported Python version.'
            Remove-Item -Path $venvPath -Recurse -Force
            $createVenv = $true
        }
    }

    if ($createVenv) {
        if ($basePython.StartsWith('-')) {
            & $launcher.Source $basePython -m venv $venvPath
        } else {
            & $basePython -m venv $venvPath
        }
        if ($LASTEXITCODE -ne 0) {
            throw 'Could not create the virtual environment.'
        }
    }

    if (-not (Test-Path $venvPython)) {
        throw "Virtual environment Python was not found at $venvPython"
    }

    Write-Host 'Installing Python dependencies...'
    & $venvPython -m pip install -r (Join-Path $projectRoot 'requirements.txt')
    if ($LASTEXITCODE -ne 0) {
        throw 'Dependency installation failed.'
    }

    $venvPythonw = Join-Path $venvPath 'Scripts\pythonw.exe'
    if (-not (Test-Path $venvPythonw)) {
        throw "pythonw.exe was not found at $venvPythonw"
    }

    & $venvPython (Join-Path $projectRoot 'mouse_cursor_tray.py') --install-startup
    if ($LASTEXITCODE -ne 0) {
        throw 'Could not register the utility for sign-in startup.'
    }

    Write-Host ''
    Write-Host 'Installation complete. Mouse Utility will start when this Windows user signs in.'
    Write-Host 'Run launch.ps1 to start it now.'
} catch {
    Write-Host "Installation failed: $_" -ForegroundColor Red
    $exitCode = 1
} finally {
    if ($null -ne $savedPythonPath) {
        $env:PYTHONPATH = $savedPythonPath
    } else {
        Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue
    }
    if ($null -ne $savedPythonHome) {
        $env:PYTHONHOME = $savedPythonHome
    } else {
        Remove-Item Env:PYTHONHOME -ErrorAction SilentlyContinue
    }
}

if (-not $NoPause) {
    Read-Host 'Press Enter to close' | Out-Null
}
exit $exitCode
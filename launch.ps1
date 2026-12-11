param(
    [switch]$NoPause
)

$ErrorActionPreference = 'Stop'
$exitCode = 0

try {
    $projectRoot = $PSScriptRoot
    $venvPythonw = Join-Path $projectRoot '.venv\Scripts\pythonw.exe'
    $appScript = Join-Path $projectRoot 'mouse_cursor_tray.py'

    if (-not (Test-Path $venvPythonw)) {
        throw 'The virtual environment is not installed. Run install.ps1 first.'
    }

    $savedPythonPath = $env:PYTHONPATH
    $savedPythonHome = $env:PYTHONHOME
    Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue
    Remove-Item Env:PYTHONHOME -ErrorAction SilentlyContinue
    try {
        Start-Process -FilePath $venvPythonw -ArgumentList ('-E "' + $appScript + '"') -WorkingDirectory $projectRoot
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
    Write-Host 'Mouse Utility launched. Find its icon by the clock or in the hidden-icons area.'
} catch {
    Write-Host "Launch failed: $_" -ForegroundColor Red
    $exitCode = 1
}

if (-not $NoPause) {
    Read-Host 'Press Enter to close' | Out-Null
}
exit $exitCode
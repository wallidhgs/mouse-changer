param(
    [switch]$NoPause
)

$ErrorActionPreference = 'Stop'
$exitCode = 0

try {
    $projectRoot = $PSScriptRoot
    $venvPath = Join-Path $projectRoot '.venv'
    $venvPythonw = Join-Path $venvPath 'Scripts\pythonw.exe'
    $appScript = Join-Path $projectRoot 'mouse_cursor_tray.py'
    $startupKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'

    if (Test-Path $startupKey) {
        Remove-ItemProperty -Path $startupKey -Name 'Mouse Utility' -ErrorAction SilentlyContinue
    }

    if (Test-Path $venvPythonw) {
        $runningApps = Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" -ErrorAction SilentlyContinue |
            Where-Object {
                $_.ExecutablePath -and
                $_.ExecutablePath -ieq $venvPythonw -and
                $_.CommandLine -and
                $_.CommandLine.IndexOf($appScript, [StringComparison]::OrdinalIgnoreCase) -ge 0
            }
        foreach ($process in $runningApps) {
            Stop-Process -Id $process.ProcessId -Force -ErrorAction SilentlyContinue
        }
    }

    if (Test-Path $venvPath) {
        Remove-Item -Path $venvPath -Recurse -Force
    }

    Write-Host 'Startup registration and the project virtual environment have been removed.'
    Write-Host 'Project files and cursor-set archives were left untouched.'
} catch {
    Write-Host "Uninstall failed: $_" -ForegroundColor Red
    $exitCode = 1
}

if (-not $NoPause) {
    Read-Host 'Press Enter to close' | Out-Null
}
exit $exitCode
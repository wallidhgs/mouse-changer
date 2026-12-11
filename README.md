# Mouse Utility

Windows system-tray app for switching cursor schemes from the `cursor-sets` folder. Right-click the tray icon to reset, refresh, choose a cursor set, or close the app.

## Requirements

- Windows 10 or later
- Python 3.10 or later
- Internet access for the first dependency installation

## Install And Start

Double-click `install.ps1` to create `.venv`, install the dependencies, and register Mouse Utility to start when the current Windows user signs in. Then double-click `launch.ps1` to start it now. The tray icon may be under the hidden-icons arrow by the clock.

The scripts display a completion prompt when launched interactively. If your PowerShell execution policy prevents running them, open PowerShell in this folder and run:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\install.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\launch.ps1
```

## Manual Setup

From PowerShell in the project folder:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe mouse_cursor_tray.py --check
.\.venv\Scripts\pythonw.exe mouse_cursor_tray.py
```

To enable or disable current-user sign-in startup manually:

```powershell
.\.venv\Scripts\python.exe mouse_cursor_tray.py --install-startup
.\.venv\Scripts\python.exe mouse_cursor_tray.py --remove-startup
```

## Startup Behavior

This utility uses the current user's Windows sign-in startup registry entry. It is intentionally not installed as a Windows service: services run in an isolated session and cannot reliably show an interactive tray icon on the signed-in desktop. Sign-in startup provides the expected tray behavior without administrator privileges.

## Uninstall

Double-click `uninstall.ps1` to remove the sign-in entry and `.venv`. The script leaves the application source and cursor archives in place. If the app was started outside `.venv`, close it from its tray menu before uninstalling.

If PowerShell blocks the script, run:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\uninstall.ps1
```

## Cursor Sets

Each usable zip must contain a `.crs` file with a valid `[Arrow]` entry. Missing or invalid cursor roles fall back to the Windows cursor scheme. Archives without CRS metadata are skipped.

Standalone `.cur` and `.ani` files in `cursor-sets` are also listed by filename without the extension (for example, `Giant.cur` appears as `Giant`). Choosing one applies it to the main arrow cursor only; all other cursors remain at their Windows defaults.

Go to <https://www.rw-designer.com/cursor-library> for additional cursor sets

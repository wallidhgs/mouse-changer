# Mouse Utility Development Guide

## Overview

This is a Windows Python tray utility. Right-click its tray icon to reset the cursor scheme, refresh the zip folder, choose a cursor set, or close the app. Each set's menu icon is rendered from the `[Arrow]` cursor in its CRS file.

The app reads `cursor-sets/*.zip` directly. Each usable archive must contain a `.crs` file whose cursor paths refer to `.cur` or `.ani` files in that archive. Archives without a CRS file are skipped; currently `green.zip` and `redset.zip` need CRS metadata before they can be applied.

## Setup And Run

Use Python 3.10 or later on Windows:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe mouse_cursor_tray.py --check
.\.venv\Scripts\pythonw.exe mouse_cursor_tray.py
```

`--check` lists the schemes found and explains why an archive was skipped. During development, run the app with `python.exe` instead of `pythonw.exe` to see startup errors in the console.

## Sign-In Startup

Register or remove the current interpreter in the current user's Windows sign-in startup list:

```powershell
.\.venv\Scripts\python.exe mouse_cursor_tray.py --install-startup
.\.venv\Scripts\python.exe mouse_cursor_tray.py --remove-startup
```

This is a per-user logon app, not a Windows service. Services run outside the signed-in desktop session and are not an appropriate host for an interactive tray icon.

## Cursor Behavior

Applying a set first reloads the cursor scheme currently configured for the user, then uses Windows `SetSystemCursor` for each valid entry in its CRS file. Missing or invalid entries are skipped and keep the Windows default; the utility reports which entries were skipped. `[Arrow]` is required for a set to be listed and applied. Changes made by this utility are session-only and are not written into the Windows cursor registry settings.

Keep CRS section names aligned with Windows cursor roles, and keep `[Arrow]` present because it supplies the menu preview.

`Refresh` rescans the zip files and rebuilds the submenu; it does not require restarting the app.

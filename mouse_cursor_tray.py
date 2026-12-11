import argparse
import configparser
import ctypes
from ctypes import wintypes
from dataclasses import dataclass, field
import os
from pathlib import Path
import posixpath
import subprocess
import sys
import tempfile
import zipfile


CURSOR_IDS = {
    "arrow": 32512,
    "ibeam": 32513,
    "wait": 32514,
    "crosshair": 32515,
    "uparrow": 32516,
    "sizenwse": 32642,
    "sizenesw": 32643,
    "sizewe": 32644,
    "sizens": 32645,
    "sizeall": 32646,
    "no": 32648,
    "hand": 32649,
    "appstarting": 32650,
    "help": 32651,
    "nwpen": 32631,
}
CURSOR_LABELS = {
    32512: "Arrow",
    32513: "IBeam",
    32514: "Wait",
    32515: "Crosshair",
    32516: "UpArrow",
    32631: "NWPen",
    32642: "SizeNWSE",
    32643: "SizeNESW",
    32644: "SizeWE",
    32645: "SizeNS",
    32646: "SizeAll",
    32648: "No",
    32649: "Hand",
    32650: "AppStarting",
    32651: "Help",
}
STARTUP_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
STARTUP_VALUE = "Mouse Utility"


@dataclass
class CursorScheme:
    name: str
    archive: Path
    crs_member: str
    cursors: dict[int, Path]
    preview_path: Path
    issues: list[str] = field(default_factory=list)
    preview_image: object = None


def _safe_member_path(path: str) -> str:
    normalized = posixpath.normpath(path.replace("\\", "/"))
    if normalized in ("", ".") or normalized.startswith("../") or normalized == "..":
        raise ValueError(f"Invalid archive path: {path}")
    if normalized.startswith("/") or (len(normalized) > 1 and normalized[1] == ":"):
        raise ValueError(f"Absolute archive path is not allowed: {path}")
    return normalized


def _read_scheme(archive: Path, zip_file: zipfile.ZipFile, crs_info: zipfile.ZipInfo,
                 cache_dir: Path, index: int, member_index: dict[str, zipfile.ZipInfo]) -> CursorScheme:
    crs_member = _safe_member_path(crs_info.filename)
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    parser.optionxform = str
    parser.read_string(zip_file.read(crs_info).decode("utf-8-sig"))

    cursor_data = {}
    seen_cursor_ids = set()
    issues = []
    for section in parser.sections():
        cursor_id = CURSOR_IDS.get(section.casefold())
        if cursor_id is None:
            continue
        seen_cursor_ids.add(cursor_id)

        relative_path = parser.get(section, "Path", fallback="").strip()
        if not relative_path:
            issues.append(f"[{section}] has no Path; that cursor will use the Windows default")
            continue
        try:
            relative_path = relative_path.replace("\\", "/")
            if relative_path.startswith("/") or (len(relative_path) > 1 and relative_path[1] == ":"):
                raise ValueError("absolute cursor path")
            member = _safe_member_path(posixpath.join(posixpath.dirname(crs_member), relative_path))
            info = member_index.get(member.casefold())
            if info is None:
                raise ValueError(f"references missing file: {relative_path}")
            suffix = Path(member).suffix.casefold()
            if suffix not in (".cur", ".ani"):
                raise ValueError(f"unsupported cursor file: {relative_path}")
            if info.file_size > 16 * 1024 * 1024:
                raise ValueError(f"cursor file is unexpectedly large: {relative_path}")
            cursor_data[cursor_id] = (suffix, zip_file.read(info))
        except Exception as error:
            issues.append(f"[{section}] {error}; that cursor will use the Windows default")

    if CURSOR_IDS["arrow"] not in cursor_data:
        raise ValueError("The CRS file has no usable [Arrow] cursor")

    missing_roles = [CURSOR_LABELS[cursor_id] for cursor_id in CURSOR_IDS.values()
                     if cursor_id not in seen_cursor_ids]
    if missing_roles:
        issues.append(f"CRS does not define {', '.join(missing_roles)}; those cursors will use Windows defaults")

    set_name = crs_info.filename.rsplit("/", 1)[-1]
    set_name = Path(set_name).stem
    name = archive.stem if set_name.casefold() == archive.stem.casefold() else f"{archive.stem} - {set_name}"
    asset_dir = cache_dir / f"set-{index:03d}"
    asset_dir.mkdir(parents=True, exist_ok=True)
    cursors = {}
    for cursor_id, (suffix, data) in cursor_data.items():
        cursor_path = asset_dir / f"{cursor_id}{suffix}"
        cursor_path.write_bytes(data)
        cursors[cursor_id] = cursor_path

    return CursorScheme(
        name=name,
        archive=archive,
        crs_member=crs_info.filename,
        cursors=cursors,
        preview_path=cursors[CURSOR_IDS["arrow"]],
        issues=issues,
    )


def scan_cursor_sets(cursor_dir: Path, cache_dir: Path) -> tuple[list[CursorScheme], list[str]]:
    schemes = []
    warnings = []
    archives = sorted(cursor_dir.glob("*.zip"), key=lambda path: path.name.casefold())

    for archive in archives:
        try:
            with zipfile.ZipFile(archive) as zip_file:
                member_index = {}
                crs_files = []
                for info in zip_file.infolist():
                    if info.is_dir():
                        continue
                    normalized = _safe_member_path(info.filename)
                    member_index.setdefault(normalized.casefold(), info)
                    if normalized.casefold().endswith(".crs"):
                        crs_files.append(info)
                if not crs_files:
                    warnings.append(f"{archive.name}: no .crs file")
                    continue

                for crs_info in sorted(crs_files, key=lambda item: item.filename.casefold()):
                    try:
                        scheme = _read_scheme(archive, zip_file, crs_info, cache_dir, len(schemes), member_index)
                        schemes.append(scheme)
                        for issue in scheme.issues:
                            warnings.append(f"{scheme.name}: {issue}")
                    except (configparser.Error, UnicodeError, ValueError, KeyError, OSError, zipfile.BadZipFile) as error:
                        warnings.append(f"{archive.name}/{crs_info.filename}: {error}")
        except (OSError, ValueError, zipfile.BadZipFile) as error:
            warnings.append(f"{archive.name}: {error}")

    cursor_files = sorted(
        (path for path in cursor_dir.glob("*")
         if path.is_file() and path.suffix.casefold() in (".cur", ".ani")),
        key=lambda path: path.name.casefold(),
    )
    for cursor_file in cursor_files:
        schemes.append(CursorScheme(
            name=cursor_file.stem,
            archive=cursor_file,
            crs_member="",
            cursors={CURSOR_IDS["arrow"]: cursor_file},
            preview_path=cursor_file,
        ))

    return schemes, warnings


def render_cursor_preview(cursor_path: Path):
    if os.name != "nt":
        raise OSError("Cursor previews require Windows")

    class BitmapInfoHeader(ctypes.Structure):
        _fields_ = [
            ("biSize", wintypes.DWORD),
            ("biWidth", wintypes.LONG),
            ("biHeight", wintypes.LONG),
            ("biPlanes", wintypes.WORD),
            ("biBitCount", wintypes.WORD),
            ("biCompression", wintypes.DWORD),
            ("biSizeImage", wintypes.DWORD),
            ("biXPelsPerMeter", wintypes.LONG),
            ("biYPelsPerMeter", wintypes.LONG),
            ("biClrUsed", wintypes.DWORD),
            ("biClrImportant", wintypes.DWORD),
        ]

    class RgbQuad(ctypes.Structure):
        _fields_ = [("blue", wintypes.BYTE), ("green", wintypes.BYTE),
                    ("red", wintypes.BYTE), ("reserved", wintypes.BYTE)]

    class BitmapInfo(ctypes.Structure):
        _fields_ = [("bmiHeader", BitmapInfoHeader), ("bmiColors", RgbQuad * 1)]

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
    user32.LoadCursorFromFileW.argtypes = [wintypes.LPCWSTR]
    user32.LoadCursorFromFileW.restype = ctypes.c_void_p
    user32.GetDC.argtypes = [wintypes.HWND]
    user32.GetDC.restype = wintypes.HDC
    user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
    user32.DrawIconEx.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_void_p,
                                  ctypes.c_int, ctypes.c_int, wintypes.UINT, ctypes.c_void_p, wintypes.UINT]
    user32.DrawIconEx.restype = wintypes.BOOL
    user32.DestroyCursor.argtypes = [ctypes.c_void_p]
    user32.DestroyCursor.restype = wintypes.BOOL
    gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
    gdi32.CreateCompatibleDC.restype = wintypes.HDC
    gdi32.CreateDIBSection.argtypes = [wintypes.HDC, ctypes.POINTER(BitmapInfo), wintypes.UINT,
                                       ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p, wintypes.DWORD]
    gdi32.CreateDIBSection.restype = ctypes.c_void_p
    gdi32.SelectObject.argtypes = [wintypes.HDC, ctypes.c_void_p]
    gdi32.SelectObject.restype = ctypes.c_void_p
    gdi32.DeleteObject.argtypes = [ctypes.c_void_p]
    gdi32.DeleteObject.restype = wintypes.BOOL
    gdi32.DeleteDC.argtypes = [wintypes.HDC]
    gdi32.DeleteDC.restype = wintypes.BOOL

    width = height = 32
    cursor = user32.LoadCursorFromFileW(str(cursor_path))
    if not cursor:
        raise ctypes.WinError(ctypes.get_last_error())

    screen_dc = None
    memory_dc = None
    bitmap = None
    previous_bitmap = None
    try:
        screen_dc = user32.GetDC(None)
        if not screen_dc:
            raise ctypes.WinError(ctypes.get_last_error())
        memory_dc = gdi32.CreateCompatibleDC(screen_dc)
        if not memory_dc:
            raise ctypes.WinError(ctypes.get_last_error())

        bitmap_info = BitmapInfo()
        bitmap_info.bmiHeader.biSize = ctypes.sizeof(BitmapInfoHeader)
        bitmap_info.bmiHeader.biWidth = width
        bitmap_info.bmiHeader.biHeight = -height
        bitmap_info.bmiHeader.biPlanes = 1
        bitmap_info.bmiHeader.biBitCount = 32
        bitmap_info.bmiHeader.biCompression = 0
        pixels = ctypes.c_void_p()
        bitmap = gdi32.CreateDIBSection(screen_dc, ctypes.byref(bitmap_info), 0,
                                        ctypes.byref(pixels), None, 0)
        if not bitmap:
            raise ctypes.WinError(ctypes.get_last_error())
        previous_bitmap = gdi32.SelectObject(memory_dc, bitmap)
        if not previous_bitmap:
            raise ctypes.WinError(ctypes.get_last_error())
        if not user32.DrawIconEx(memory_dc, 0, 0, cursor, width, height, 0, None, 0x0003):
            raise ctypes.WinError(ctypes.get_last_error())

        raw_pixels = ctypes.string_at(pixels, width * height * 4)
    finally:
        if previous_bitmap and memory_dc:
            gdi32.SelectObject(memory_dc, previous_bitmap)
        if bitmap:
            gdi32.DeleteObject(bitmap)
        if memory_dc:
            gdi32.DeleteDC(memory_dc)
        if screen_dc:
            user32.ReleaseDC(None, screen_dc)
        user32.DestroyCursor(cursor)

    from PySide6.QtGui import QImage

    image = QImage(raw_pixels, width, height, width * 4, QImage.Format.Format_ARGB32)
    return image.copy()


def apply_cursor_scheme(scheme: CursorScheme) -> None:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.LoadCursorFromFileW.argtypes = [wintypes.LPCWSTR]
    user32.LoadCursorFromFileW.restype = ctypes.c_void_p
    user32.SetSystemCursor.argtypes = [ctypes.c_void_p, wintypes.DWORD]
    user32.SetSystemCursor.restype = wintypes.BOOL
    user32.DestroyCursor.argtypes = [ctypes.c_void_p]
    user32.DestroyCursor.restype = wintypes.BOOL

    loaded = []
    issues = list(scheme.issues)
    try:
        for cursor_id, path in scheme.cursors.items():
            ctypes.set_last_error(0)
            handle = user32.LoadCursorFromFileW(str(path))
            if not handle:
                error = ctypes.WinError(ctypes.get_last_error())
                issues.append(f"{CURSOR_LABELS[cursor_id]} could not be loaded and was skipped ({error})")
                continue
            loaded.append((cursor_id, handle))

        if not any(cursor_id == CURSOR_IDS["arrow"] for cursor_id, _ in loaded):
            raise OSError("The Arrow cursor could not be loaded; no cursors were changed")

        reset_system_cursors()
        for index, (cursor_id, handle) in enumerate(loaded):
            ctypes.set_last_error(0)
            if not user32.SetSystemCursor(handle, cursor_id):
                error = ctypes.WinError(ctypes.get_last_error())
                user32.DestroyCursor(handle)
                loaded[index] = (cursor_id, None)
                issues.append(f"{CURSOR_LABELS[cursor_id]} could not be applied and was skipped ({error})")
                continue
            loaded[index] = (cursor_id, None)
        return issues
    except Exception:
        for _, handle in loaded:
            if handle:
                user32.DestroyCursor(handle)
        raise


def reset_system_cursors() -> None:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.SystemParametersInfoW.argtypes = [wintypes.UINT, wintypes.UINT, ctypes.c_void_p, wintypes.UINT]
    user32.SystemParametersInfoW.restype = wintypes.BOOL
    ctypes.set_last_error(0)
    if not user32.SystemParametersInfoW(0x0057, 0, None, 0x0002):
        raise ctypes.WinError(ctypes.get_last_error())


def _startup_command() -> str:
    executable = Path(sys.executable)
    if executable.name.casefold() == "python.exe":
        windowless = executable.with_name("pythonw.exe")
        if windowless.exists():
            executable = windowless
    return subprocess.list2cmdline([str(executable), "-E", str(Path(__file__).resolve())])


def install_startup() -> None:
    if os.name != "nt":
        raise OSError("Logon startup registration is available only on Windows")
    import winreg

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, STARTUP_KEY, 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, STARTUP_VALUE, 0, winreg.REG_SZ, _startup_command())


def remove_startup() -> None:
    if os.name != "nt":
        raise OSError("Logon startup registration is available only on Windows")
    import winreg

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, STARTUP_KEY, 0, winreg.KEY_SET_VALUE) as key:
        try:
            winreg.DeleteValue(key, STARTUP_VALUE)
        except FileNotFoundError:
            pass


def run_tray(cursor_dir: Path) -> int:
    try:
        from PySide6.QtGui import QAction, QIcon, QPainter, QPainterPath, QPen, QPixmap
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon
    except ImportError as error:
        raise RuntimeError("PySide6 is required. Install it with: python -m pip install -r requirements.txt") from error

    class MouseUtility:
        def __init__(self):
            self.cache = tempfile.TemporaryDirectory(prefix="mouse-utility-")
            self.cache_dir = Path(self.cache.name)
            self.schemes = []
            self.menu = QMenu()
            self.cursor_menu = QMenu("Cursors", self.menu)
            tray_icon = QIcon(str(Path(__file__).resolve().parent / "icon.ico"))
            if tray_icon.isNull():
                tray_icon = self._fallback_icon()
            self.tray = QSystemTrayIcon(tray_icon)
            self.tray.setToolTip("Mouse Utility")

            self.menu.addAction("Reset", self.reset)
            self.menu.addAction("Refresh", self.refresh)
            self.menu.addMenu(self.cursor_menu)
            self.menu.addSeparator()
            self.menu.addAction("Close", QApplication.quit)
            self.tray.setContextMenu(self.menu)
            self.refresh(notify=False)
            self.tray.show()

        @staticmethod
        def _fallback_icon():
            pixmap = QPixmap(32, 32)
            pixmap.fill(Qt.GlobalColor.transparent)
            painter = QPainter(pixmap)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            pointer = QPainterPath()
            pointer.moveTo(7, 3)
            pointer.lineTo(7, 26)
            pointer.lineTo(13, 20)
            pointer.lineTo(18, 30)
            pointer.lineTo(22, 28)
            pointer.lineTo(17, 18)
            pointer.lineTo(26, 18)
            pointer.closeSubpath()
            painter.setPen(QPen(Qt.GlobalColor.white, 3))
            painter.setBrush(Qt.GlobalColor.black)
            painter.drawPath(pointer)
            painter.end()
            return QIcon(pixmap)

        def refresh(self, notify=True):
            self.schemes, warnings = scan_cursor_sets(cursor_dir, self.cache_dir)
            for scheme in self.schemes:
                try:
                    scheme.preview_image = render_cursor_preview(scheme.preview_path)
                except OSError as error:
                    warnings.append(f"{scheme.name}: preview unavailable ({error})")

            self.cursor_menu.clear()
            for scheme in self.schemes:
                icon = QIcon()
                if scheme.preview_image is not None:
                    icon = QIcon(QPixmap.fromImage(scheme.preview_image))
                action = QAction(icon, scheme.name, self.cursor_menu)
                action.triggered.connect(lambda checked=False, selected=scheme: self.apply(selected))
                self.cursor_menu.addAction(action)
            self.cursor_menu.setEnabled(bool(self.schemes))

            if notify:
                if warnings:
                    message = f"Loaded {len(self.schemes)} set(s). " + "; ".join(warnings[:3])
                    if len(warnings) > 3:
                        message += f"; and {len(warnings) - 3} more"
                else:
                    message = f"Loaded {len(self.schemes)} cursor set(s)."
                self.tray.showMessage("Mouse Utility", message, QSystemTrayIcon.MessageIcon.Information, 6000)

        def apply(self, scheme):
            try:
                issues = apply_cursor_scheme(scheme)
                message = f"Applied {scheme.name}."
                if issues:
                    message += " Some cursors use Windows defaults: " + "; ".join(issues[:3])
                    if len(issues) > 3:
                        message += f"; and {len(issues) - 3} more"
                self.tray.showMessage("Mouse Utility", message,
                                      QSystemTrayIcon.MessageIcon.Information, 4000)
            except OSError as error:
                self.tray.showMessage("Mouse Utility", f"Could not apply {scheme.name}: {error}",
                                      QSystemTrayIcon.MessageIcon.Critical, 7000)

        def reset(self):
            try:
                reset_system_cursors()
                self.tray.showMessage("Mouse Utility", "Restored the Windows cursor scheme.",
                                      QSystemTrayIcon.MessageIcon.Information, 4000)
            except OSError as error:
                self.tray.showMessage("Mouse Utility", f"Could not reset cursors: {error}",
                                      QSystemTrayIcon.MessageIcon.Critical, 7000)

        def close(self):
            self.tray.hide()
            self.cache.cleanup()

    app = QApplication([sys.argv[0]])
    app.setApplicationName("Mouse Utility")
    app.setQuitOnLastWindowClosed(False)
    utility = MouseUtility()
    app.aboutToQuit.connect(utility.close)
    return app.exec()


def main() -> int:
    parser = argparse.ArgumentParser(description="Switch Windows cursor sets from the system tray.")
    parser.add_argument("--cursor-dir", type=Path, default=Path(__file__).resolve().parent / "cursor-sets",
                        help="Folder containing cursor-set zip files or standalone cursor files")
    parser.add_argument("--check", action="store_true", help="List usable cursor sets and skipped archives")
    parser.add_argument("--install-startup", action="store_true", help="Run this utility when you sign in")
    parser.add_argument("--remove-startup", action="store_true", help="Remove this utility from sign-in startup")
    args = parser.parse_args()

    if args.install_startup:
        install_startup()
        print("Mouse Utility will start when this Windows user signs in.")
        return 0
    if args.remove_startup:
        remove_startup()
        print("Mouse Utility was removed from sign-in startup.")
        return 0
    if args.check:
        with tempfile.TemporaryDirectory(prefix="mouse-utility-check-") as temporary:
            schemes, warnings = scan_cursor_sets(args.cursor_dir, Path(temporary))
        for scheme in schemes:
            if scheme.crs_member:
                print(f"{scheme.name}: {scheme.archive.name}/{scheme.crs_member}")
            else:
                print(f"{scheme.name}: {scheme.archive.name} (Arrow only)")
        for warning in warnings:
            print(f"Skipped: {warning}")
        return 0 if schemes else 1
    if os.name != "nt":
        parser.error("The tray utility can only run on Windows.")
    return run_tray(args.cursor_dir)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, RuntimeError) as error:
        print(error, file=sys.stderr)
        raise SystemExit(1)
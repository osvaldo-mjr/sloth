"""The name Windows puts on Sloth's notices, which would otherwise be Python's, the program that runs it.

Windows names a notice after the application its process says it is. `adopt` says it, once, before the tray icon
exists. `register`, which the installer calls, tells Windows what that application is called and which picture it
wears: one key under the current user's `Software\\Classes\\AppUserModelId`. The uninstaller calls `unregister`.
"""
import ctypes
import winreg
from ctypes import wintypes

from sloth.icon import icon_file

APP_ID = "Sloth.Reader"
KEY = rf"Software\Classes\AppUserModelId\{APP_ID}"
_NAME = "Sloth"


def adopt() -> bool:
    """Tells Windows this process is Sloth. False when Windows will not have it: the notices then say Python, and
    nothing else changes."""
    try:
        shell32 = ctypes.WinDLL("shell32")
        shell32.SetCurrentProcessExplicitAppUserModelID.argtypes = [wintypes.LPCWSTR]
        shell32.SetCurrentProcessExplicitAppUserModelID.restype = ctypes.c_long
        return shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID) == 0
    except (OSError, AttributeError):
        return False


def _write(values: dict[str, str]) -> None:
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, KEY) as key:
        for name, value in values.items():
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)


def _delete() -> None:
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, KEY)
    except FileNotFoundError:
        pass


def register() -> None:
    _write({"DisplayName": _NAME, "IconUri": str(icon_file(256))})


def unregister() -> None:
    _delete()

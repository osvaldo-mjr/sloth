"""Whether the program starts with Windows: one value in the current user's Run key."""
import sys
import winreg
from pathlib import Path

from sloth import paths

_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
_NAME = "Sloth"


def command() -> str:
    """What Windows runs at sign-in. The launcher when it is there: Windows lists a startup app under the name of the
    program its command opens, so pythonw would be listed as Python."""
    launcher = paths.launcher()
    if launcher.exists():
        return f'"{launcher}"'
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    return f'"{pythonw}" -m sloth'


def _read_value() -> str | None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _KEY) as key:
            return winreg.QueryValueEx(key, _NAME)[0]
    except FileNotFoundError:
        return None


def _write_value(value: str) -> None:
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _KEY) as key:
        winreg.SetValueEx(key, _NAME, 0, winreg.REG_SZ, value)


def _delete_value() -> None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, _NAME)
    except FileNotFoundError:
        pass


def enabled() -> bool:
    return _read_value() is not None


def set_enabled(on: bool) -> None:
    if on:
        _write_value(command())
    elif enabled():
        _delete_value()

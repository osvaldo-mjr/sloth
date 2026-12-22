"""Lets only one copy of the program run: a named mutex that the first copy takes and keeps until it exits."""

import ctypes
from ctypes import wintypes

_ERROR_ALREADY_EXISTS = 183

_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
_kernel32.CreateMutexW.restype = wintypes.HANDLE

_kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
_kernel32.CloseHandle.restype = wintypes.BOOL

_held: list[int] = []  # the handle lives as long as the process does


def acquire(name: str = "Local\\Sloth") -> bool:
    """True for the first copy; False when another copy already holds the name."""
    handle = _kernel32.CreateMutexW(None, False, name)
    if not handle:
        return True  # cannot tell: better two copies than none
    if ctypes.get_last_error() == _ERROR_ALREADY_EXISTS:
        _kernel32.CloseHandle(handle)
        return False
    _held.append(handle)
    return True

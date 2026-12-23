"""Sharpness on a scaled display for the one thread that draws the pronunciations window, never for the process.

The tray icon lives on another thread and was made for an unaware process; a process-wide call would change how it is
drawn. So the window's thread alone is made per-monitor aware before it creates a window, and everything it measures
is in that thread's real pixels: the display's scale, and the primary screen's work area.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes

_PER_MONITOR_AWARE_V2 = ctypes.c_void_p(-4)  # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2
_SPI_GETWORKAREA = 0x0030
_BASE_DPI = 96


def _user32():
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
    user32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
    user32.GetThreadDpiAwarenessContext.argtypes = []
    user32.GetThreadDpiAwarenessContext.restype = ctypes.c_void_p
    user32.GetAwarenessFromDpiAwarenessContext.argtypes = [ctypes.c_void_p]
    user32.GetAwarenessFromDpiAwarenessContext.restype = ctypes.c_int
    user32.GetDpiForWindow.argtypes = [wintypes.HWND]
    user32.GetDpiForWindow.restype = wintypes.UINT
    user32.SystemParametersInfoW.argtypes = [wintypes.UINT, wintypes.UINT, ctypes.c_void_p, wintypes.UINT]
    user32.SystemParametersInfoW.restype = wintypes.BOOL
    return user32


def make_thread_aware() -> bool:
    """Makes the calling thread per-monitor aware (v2). False when this Windows refuses; the window is then drawn as
    Windows scales it, blurry but whole."""
    try:
        return bool(_user32().SetThreadDpiAwarenessContext(_PER_MONITOR_AWARE_V2))
    except (OSError, AttributeError):
        return False


def thread_awareness() -> int:
    """0 unaware, 1 system aware, 2 per-monitor aware: the calling thread's."""
    user32 = _user32()
    return user32.GetAwarenessFromDpiAwarenessContext(user32.GetThreadDpiAwarenessContext())


def window_scale(hwnd: int) -> float:
    """The scale of the display the window is on, 1.0 at 100%; 1.0 when it cannot be read."""
    try:
        dpi = _user32().GetDpiForWindow(hwnd)
    except (OSError, AttributeError):
        return 1.0
    return dpi / _BASE_DPI if dpi else 1.0


def work_area() -> tuple[int, int, int, int]:
    """Left, top, right and bottom of the primary screen without the taskbar, in the calling thread's pixels."""
    rect = wintypes.RECT()
    if not _user32().SystemParametersInfoW(_SPI_GETWORKAREA, 0, ctypes.byref(rect), 0):
        raise ctypes.WinError(ctypes.get_last_error())
    return rect.left, rect.top, rect.right, rect.bottom

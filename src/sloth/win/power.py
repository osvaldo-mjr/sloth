"""Power: ask Windows never to slow this process down for having no visible window."""

import ctypes
from ctypes import wintypes

_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

PROCESS_POWER_THROTTLING = 4  # ProcessPowerThrottling, of PROCESS_INFORMATION_CLASS
_CURRENT_VERSION = 1
_EXECUTION_SPEED = 0x1


class _ThrottlingState(ctypes.Structure):
    _fields_ = [("Version", wintypes.DWORD), ("ControlMask", wintypes.DWORD), ("StateMask", wintypes.DWORD)]


_kernel32.GetCurrentProcess.argtypes = []
_kernel32.GetCurrentProcess.restype = wintypes.HANDLE
_kernel32.SetProcessInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
_kernel32.SetProcessInformation.restype = wintypes.BOOL


def never_throttle() -> bool:
    """Takes execution speed out of Windows' hands (control 1, state 0), so a tray program is not put on slow cores.

    True when Windows accepted it. Nothing here needs administrator rights.
    """
    state = _ThrottlingState(Version=_CURRENT_VERSION, ControlMask=_EXECUTION_SPEED, StateMask=0)
    return bool(_kernel32.SetProcessInformation(
        _kernel32.GetCurrentProcess(), PROCESS_POWER_THROTTLING, ctypes.byref(state), ctypes.sizeof(state)))

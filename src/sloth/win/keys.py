"""The keyboard: read a shortcut (and name the key of one), listen for it system-wide, and send the chord (Ctrl+C) that
copies the selection."""

import ctypes
import itertools
import logging
import threading
import time
from collections.abc import Callable, Sequence
from ctypes import wintypes

_log = logging.getLogger(__name__)
_user32 = ctypes.WinDLL("user32", use_last_error=True)

MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN, MOD_NOREPEAT = 0x0001, 0x0002, 0x0004, 0x0008, 0x4000
VK_CONTROL, VK_C, VK_INSERT, VK_SPACE = 0x11, 0x43, 0x2D, 0x20
VK_LSHIFT, VK_RSHIFT, VK_LCONTROL, VK_RCONTROL, VK_LMENU, VK_RMENU, VK_LWIN, VK_RWIN = (
    0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5, 0x5B, 0x5C)
WM_HOTKEY, WM_QUIT = 0x0312, 0x0012
INPUT_KEYBOARD, KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP = 1, 0x0001, 0x0002
PM_NOREMOVE = 0x0000

_MODIFIERS = {"ctrl": MOD_CONTROL, "shift": MOD_SHIFT, "alt": MOD_ALT, "win": MOD_WIN}
_KEYS = {
    **{chr(c).lower(): c for c in range(ord("A"), ord("Z") + 1)},
    **{chr(c): c for c in range(ord("0"), ord("9") + 1)},
    **{f"f{n}": 0x70 + n - 1 for n in range(1, 25)},
    "space": 0x20, "enter": 0x0D, "tab": 0x09, "esc": 0x1B, "backspace": 0x08, "insert": 0x2D, "delete": 0x2E,
    "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22, "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
}
# Every modifier on both sides: any of them still down would turn the copy chord into another command.
_MODIFIER_KEYS = (VK_LCONTROL, VK_RCONTROL, VK_LSHIFT, VK_RSHIFT, VK_LMENU, VK_RMENU, VK_LWIN, VK_RWIN)
# Insert is the dedicated key only with the extended flag; without it Windows reads the keypad's 0.
_EXTENDED = {VK_RCONTROL, VK_RMENU, VK_LWIN, VK_RWIN, VK_INSERT}
# The chords that copy. Ctrl+Insert is there to be tried at real windows: in a terminal, Ctrl+C with nothing selected
# is an interrupt.
_CHORDS = {
    "ctrl+c": [(VK_CONTROL, True), (VK_C, True), (VK_C, False), (VK_CONTROL, False)],
    "ctrl+insert": [(VK_CONTROL, True), (VK_INSERT, True), (VK_INSERT, False), (VK_CONTROL, False)],
}
_RELEASE_STEP = 0.01  # seconds between looks at the keyboard while waiting for the shortcut to be let go
_THREAD_TIMEOUT = 5.0  # seconds start and stop wait for the listener's thread before saying so and going on
# Each listener's own registration id. One listener per shortcut lives in one process, each on its thread with no
# window, and with one id for all, which registration UnregisterHotKey(NULL, id) gives back would rest on how Windows
# pairs a thread with a NULL window's ids. Applications may use 0x0000 to 0xBFFF.
_hotkey_ids = itertools.count(1)


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]


class _EVENT(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    """One record of SendInput. The mouse member is declared only so the union has the size Windows checks."""
    _anonymous_ = ("event",)
    _fields_ = [("type", wintypes.DWORD), ("event", _EVENT)]


_user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
_user32.SendInput.restype = wintypes.UINT
_user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
_user32.GetAsyncKeyState.restype = ctypes.c_short
_user32.MapVirtualKeyW.argtypes = [wintypes.UINT, wintypes.UINT]
_user32.MapVirtualKeyW.restype = wintypes.UINT
_user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
_user32.RegisterHotKey.restype = wintypes.BOOL
_user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
_user32.UnregisterHotKey.restype = wintypes.BOOL
_user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
_user32.GetMessageW.restype = wintypes.BOOL
_user32.PeekMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT]
_user32.PeekMessageW.restype = wintypes.BOOL
_user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
_user32.PostThreadMessageW.restype = wintypes.BOOL


class HotkeyTaken(OSError):
    """Windows refused the shortcut, almost always because another program registered it first."""


def parse_combo(combo: str) -> tuple[int, int]:
    """"ctrl+shift+space" -> (MOD_CONTROL | MOD_SHIFT | MOD_NOREPEAT, VK_SPACE). One key and at least one modifier."""
    modifiers, key = 0, None
    for part in (p.strip().lower() for p in combo.split("+")):
        if part in _MODIFIERS:
            if modifiers & _MODIFIERS[part]:
                raise ValueError(f"{part!r} appears twice in the shortcut {combo!r}")
            modifiers |= _MODIFIERS[part]
        elif part in _KEYS:
            if key is not None:
                raise ValueError(f"the shortcut {combo!r} has more than one key besides its modifiers")
            key = _KEYS[part]
        else:
            raise ValueError(f"unknown key {part!r} in the shortcut {combo!r}")
    if key is None or not modifiers:
        raise ValueError(f"the shortcut {combo!r} needs one key and at least one of ctrl, shift, alt, win")
    if modifiers == MOD_CONTROL and key in (VK_C, VK_INSERT):
        # A registered hotkey also fires on injected input, so send_copy's own chord would set it off again.
        raise ValueError(f"the shortcut {combo!r} is a copy chord, which the reader sends itself")
    return modifiers | MOD_NOREPEAT, key


_NAMES = {vk: name for name, vk in _KEYS.items()}


def key_name(vk: int) -> str | None:
    """The name parse_combo reads for the virtual key `vk`, or None when it reads none: what a key pressed in a window
    is written as in a shortcut."""
    return _NAMES.get(vk)


def _key_is_down(vk: int) -> bool:
    return bool(_user32.GetAsyncKeyState(vk) & 0x8000)


def windows_key_down() -> bool:
    """Whether either Windows key is held now. A window is not told it is: Tk leaves it out of a key's modifiers."""
    return _key_is_down(VK_LWIN) or _key_is_down(VK_RWIN)


def _inputs(events: list[tuple[int, bool]]) -> ctypes.Array:
    """SendInput's records for (virtual key, pressed) pairs, scan codes included for the windows that read those."""
    records = (INPUT * len(events))()
    for record, (vk, down) in zip(records, events):
        record.type = INPUT_KEYBOARD
        record.ki.wVk = vk
        record.ki.wScan = _user32.MapVirtualKeyW(vk, 0)  # MAPVK_VK_TO_VSC
        record.ki.dwFlags = (0 if down else KEYEVENTF_KEYUP) | (KEYEVENTF_EXTENDEDKEY if vk in _EXTENDED else 0)
    return records


def _insert(records: ctypes.Array) -> int:
    """The SendInput call itself: how many of the records Windows took."""
    return _user32.SendInput(len(records), records, ctypes.sizeof(INPUT))


def _send_input(events: list[tuple[int, bool]]) -> None:
    """Sends (virtual key, pressed) events in one call. Cut short, it first releases what it had pressed, then raises:
    a Ctrl left down would stay held for the whole system."""
    inserted = _insert(_inputs(events))
    if inserted == len(events):
        return
    error = ctypes.get_last_error()
    held: list[int] = []
    for vk, down in events[:inserted]:
        if down:
            held.append(vk)
        elif vk in held:
            held.remove(vk)
    if held:
        _insert(_inputs([(vk, False) for vk in reversed(held)]))
    raise OSError(error, f"Windows took {inserted} of {len(events)} key events")


_sleep = time.sleep


def held_keys(combo: str) -> tuple[int, ...]:
    """The keys that must be up before the copy is sent for the shortcut `combo`: every modifier on both sides, and
    the shortcut's own key. ValueError when `combo` is not a shortcut parse_combo accepts."""
    _, key = parse_combo(combo)
    return _MODIFIER_KEYS + (key,)


_DEFAULT_HELD = _MODIFIER_KEYS + (VK_SPACE,)  # held_keys("ctrl+shift+space"), the default shortcut


def send_copy(wait_release: float = 1.5, *, chord: str = "ctrl+c", held: Sequence[int] = _DEFAULT_HELD) -> bool:
    """Waits for every key in `held` to be up, then sends the copy chord to the foreground window: True.

    A shortcut's own keys still held would turn Ctrl+C into Ctrl+Shift+C, which is another command in many programs.
    A key still down after `wait_release` seconds means nothing is sent at all: False. A key-up is never injected for
    a key the person holds, because Windows would then take it as up, and the keyboard's own repeat of the shortcut's
    key would reach the window as a plain key, typing over the selection. `chord` is "ctrl+c" or "ctrl+insert".
    """
    if chord not in _CHORDS:
        raise ValueError(f"unknown copy chord {chord!r}: it is one of {', '.join(_CHORDS)}")
    steps = round(wait_release / _RELEASE_STEP)
    for step in range(steps + 1):
        if not any(_key_is_down(vk) for vk in held):
            _send_input(_CHORDS[chord])
            return True
        if step < steps:
            _sleep(_RELEASE_STEP)
    return False


class HotkeyListener:
    """A system-wide shortcut on a thread of its own, which owns the registration and the message loop it needs. Any
    number of them live side by side, each with its own combination, thread and registration id."""

    def __init__(self, combo: str, on_press: Callable[[], None]) -> None:
        self._combo = combo
        self._modifiers, self._key = parse_combo(combo)
        self._on_press = on_press
        self._id = next(_hotkey_ids)
        self._thread: threading.Thread | None = None
        self._thread_id = 0
        self._ready = threading.Event()
        self._error = 0  # the Win32 error of a refused registration
        self._failure: Exception | None = None  # anything else that went wrong before the loop started
        self._abandoned = False  # start gave up on this thread: it must not keep the shortcut if it gets there late

    def start(self) -> None:
        """Registers the shortcut and returns once it is listening.

        HotkeyTaken when Windows refuses it, the thread's own exception when setting up failed, and TimeoutError when
        the thread does not answer within a few seconds.
        """
        if self._thread is not None:
            raise RuntimeError("the listener is already running")
        self._ready.clear()
        self._error, self._failure, self._abandoned = 0, None, False
        self._thread = threading.Thread(target=self._run, name="sloth-hotkey", daemon=True)
        self._thread.start()
        if not self._ready.wait(_THREAD_TIMEOUT):
            self._abandoned = True
            if self._thread_id:
                _user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
            self._thread = None
            _log.warning("the shortcut's thread did not answer in %.0f s", _THREAD_TIMEOUT)
            raise TimeoutError(f"the shortcut's thread did not answer in {_THREAD_TIMEOUT:.0f} s")
        if self._error or self._failure:
            self._thread.join(_THREAD_TIMEOUT)
            self._thread = None
            if self._failure:
                raise self._failure
            raise HotkeyTaken(self._error, f"Windows refused the shortcut {self._combo}")

    def stop(self) -> None:
        """Ends the loop, which gives the shortcut back to Windows, and waits a few seconds for the thread to finish."""
        if self._thread is None:
            return
        if not _user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0):
            _log.warning("the shortcut's thread could not be told to stop (error %d)", ctypes.get_last_error())
        self._thread.join(_THREAD_TIMEOUT)
        if self._thread.is_alive():
            _log.warning("the shortcut's thread is still running after %.0f s; left behind", _THREAD_TIMEOUT)
        self._thread = None

    def _run(self) -> None:
        registered = False
        try:
            message = wintypes.MSG()
            self._thread_id = threading.get_native_id()
            _user32.PeekMessageW(ctypes.byref(message), None, 0, 0, PM_NOREMOVE)  # makes the queue stop() posts to
            if not _user32.RegisterHotKey(None, self._id, self._modifiers, self._key):
                self._error = ctypes.get_last_error() or -1
                return
            registered = True
            if self._abandoned:
                return
            self._ready.set()
            while _user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
                if message.message == WM_HOTKEY and message.wParam == self._id:
                    try:
                        self._on_press()
                    except Exception:
                        _log.exception("the shortcut's action failed")
        except Exception as failure:
            if self._ready.is_set():
                _log.exception("the shortcut's message loop stopped")
            else:
                self._failure = failure
        finally:
            if registered:
                _user32.UnregisterHotKey(None, self._id)
            self._ready.set()  # start never waits for a thread that has already ended

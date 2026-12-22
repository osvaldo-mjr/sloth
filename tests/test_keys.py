"""The shortcut: reading a combination, and the exact key events send_copy would send. No real key is ever sent here."""

import ctypes
import threading

import pytest

from sloth.win import keys
from sloth.win.keys import HotkeyListener, HotkeyTaken, parse_combo

MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN, MOD_NOREPEAT = 0x1, 0x2, 0x4, 0x8, 0x4000
VK_SPACE, VK_F9, VK_C, VK_R = 0x20, 0x78, 0x43, 0x52
VK_CONTROL, VK_LCONTROL, VK_RCONTROL, VK_LSHIFT, VK_RMENU, VK_LWIN = 0x11, 0xA2, 0xA3, 0xA0, 0xA5, 0x5B


def test_parse_ctrl_shift_space():
    assert parse_combo("ctrl+shift+space") == (MOD_CONTROL | MOD_SHIFT | MOD_NOREPEAT, VK_SPACE)


def test_parse_ctrl_alt_f9():
    assert parse_combo("ctrl+alt+f9") == (MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, VK_F9)


def test_parse_ignores_case_and_spaces():
    assert parse_combo("Ctrl + Shift + R") == (MOD_CONTROL | MOD_SHIFT | MOD_NOREPEAT, VK_R)


def test_parse_other_keys():
    assert parse_combo("win+1") == (MOD_WIN | MOD_NOREPEAT, 0x31)
    assert parse_combo("alt+f24") == (MOD_ALT | MOD_NOREPEAT, 0x87)
    assert parse_combo("ctrl+pagedown") == (MOD_CONTROL | MOD_NOREPEAT, 0x22)
    assert parse_combo("shift+left") == (MOD_SHIFT | MOD_NOREPEAT, 0x25)


@pytest.mark.parametrize("combo", ["ctrl+", "shift+banana", "space", "", "ctrl+shift", "ctrl+a+b", "ctrl+ctrl+a", "f25+ctrl"])
def test_parse_refuses(combo):
    with pytest.raises(ValueError):
        parse_combo(combo)


class FakeKeyboard:
    """Stands in for GetAsyncKeyState, SendInput and sleep: keys go up at given moments, events are recorded."""

    def __init__(self, monkeypatch, down: dict[int, float]) -> None:
        self.down = dict(down)  # key -> the moment it is released (float("inf"): never)
        self.now = 0.0
        self.sent: list[tuple[int, bool]] = []
        monkeypatch.setattr(keys, "_key_is_down", lambda vk: self.down.get(vk, -1.0) > self.now + 1e-9)
        monkeypatch.setattr(keys, "_send_input", self.sent.extend)
        monkeypatch.setattr(keys, "_sleep", self._sleep)

    def _sleep(self, seconds: float) -> None:
        self.now += seconds


COPY = [(VK_CONTROL, True), (VK_C, True), (VK_C, False), (VK_CONTROL, False)]


def test_send_copy_with_nothing_held_sends_ctrl_c_at_once(monkeypatch):
    keyboard = FakeKeyboard(monkeypatch, {})
    keys.send_copy()
    assert keyboard.sent == COPY
    assert keyboard.now == 0.0


def test_send_copy_waits_for_the_shortcut_to_be_released(monkeypatch):
    keyboard = FakeKeyboard(monkeypatch, {VK_LCONTROL: 0.12, VK_LSHIFT: 0.2, VK_SPACE: 0.05})
    keys.send_copy(wait_release=0.6)
    assert keyboard.sent == COPY  # released in time: no key-ups of its own
    assert abs(keyboard.now - 0.2) < 1e-6


def test_send_copy_releases_what_is_still_held_after_the_wait(monkeypatch):
    never = float("inf")
    keyboard = FakeKeyboard(monkeypatch, {VK_RCONTROL: never, VK_LSHIFT: never, VK_SPACE: never, VK_RMENU: 0.1})
    keys.send_copy(wait_release=0.6)
    assert abs(keyboard.now - 0.6) < 1e-6
    released = keyboard.sent[:-4]
    assert sorted(released) == sorted([(VK_RCONTROL, False), (VK_LSHIFT, False), (VK_SPACE, False)])
    assert keyboard.sent[-4:] == COPY  # and the held keys are not pressed back down afterwards


def test_send_copy_releases_a_held_win_key(monkeypatch):
    keyboard = FakeKeyboard(monkeypatch, {VK_LWIN: float("inf")})
    keys.send_copy(wait_release=0.0)
    assert keyboard.sent == [(VK_LWIN, False)] + COPY


def test_input_records_have_the_size_windows_expects():
    assert ctypes.sizeof(keys.INPUT) == (40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28)


def test_input_records_carry_key_up_and_extended_flags():
    records = keys._inputs([(VK_RCONTROL, False), (VK_C, True)])
    assert [r.type for r in records] == [1, 1]  # INPUT_KEYBOARD
    assert records[0].ki.wVk == VK_RCONTROL and records[0].ki.dwFlags == 0x0002 | 0x0001  # KEYUP | EXTENDEDKEY
    assert records[1].ki.wVk == VK_C and records[1].ki.dwFlags == 0
    assert records[1].ki.wScan == 0x2E  # the scan code of C, for windows that read scan codes


# The real RegisterHotKey, with a combination nobody on this machine uses. No key is pressed: WM_HOTKEY is posted.

WM_HOTKEY = 0x0312
_user32 = ctypes.WinDLL("user32", use_last_error=True)
_user32.PostThreadMessageW.argtypes = [ctypes.c_uint32, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
_user32.PostThreadMessageW.restype = ctypes.c_int


@pytest.mark.desktop
def test_listener_calls_on_press_and_survives_its_exceptions():
    pressed = threading.Event()
    calls = []

    def on_press() -> None:
        calls.append(threading.get_ident())
        if len(calls) == 1:
            raise RuntimeError("the first press fails")
        pressed.set()

    listener = HotkeyListener("ctrl+alt+f9", on_press)
    listener.start()
    thread = listener._thread
    try:
        assert _user32.PostThreadMessageW(listener._thread_id, WM_HOTKEY, 1, 0)
        assert _user32.PostThreadMessageW(listener._thread_id, WM_HOTKEY, 1, 0)
        assert pressed.wait(2)
        assert len(calls) == 2 and calls[0] != threading.get_ident()
    finally:
        listener.stop()
    assert not thread.is_alive()


@pytest.mark.desktop
def test_listener_refused_when_the_combination_is_taken():
    first = HotkeyListener("ctrl+alt+f9", lambda: None)
    first.start()
    try:
        with pytest.raises(HotkeyTaken):
            HotkeyListener("ctrl+alt+f9", lambda: None).start()
    finally:
        first.stop()
    again = HotkeyListener("ctrl+alt+f9", lambda: None)  # stop gave it back
    again.start()
    again.stop()

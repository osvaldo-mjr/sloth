"""The shortcut: reading a combination, and the exact key events send_copy would send. No real key is ever sent here."""

import ctypes
import threading
import time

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


@pytest.mark.parametrize("combo", ["ctrl+c", "Ctrl + C", "c+ctrl", "ctrl+insert"])
def test_parse_refuses_a_copy_chord(combo):
    # A registered hotkey also fires on injected input: send_copy's own chord would set the shortcut off again.
    with pytest.raises(ValueError, match="copy"):
        parse_combo(combo)


def test_parse_accepts_a_copy_key_with_other_modifiers():
    assert parse_combo("ctrl+shift+c") == (MOD_CONTROL | MOD_SHIFT | MOD_NOREPEAT, VK_C)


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


MODIFIERS = (0xA2, 0xA3, 0xA0, 0xA1, 0xA4, 0xA5, 0x5B, 0x5C)  # Ctrl, Shift, Alt and Win, left and right
NEVER = float("inf")


def test_send_copy_with_nothing_held_sends_ctrl_c_at_once(monkeypatch):
    keyboard = FakeKeyboard(monkeypatch, {})
    assert keys.send_copy() is True
    assert keyboard.sent == COPY
    assert keyboard.now == 0.0


def test_send_copy_waits_for_the_shortcut_to_be_released(monkeypatch):
    keyboard = FakeKeyboard(monkeypatch, {VK_LCONTROL: 0.12, VK_LSHIFT: 0.2, VK_SPACE: 0.05})
    assert keys.send_copy(wait_release=0.6) is True
    assert keyboard.sent == COPY  # released in time: no key-ups of its own
    assert abs(keyboard.now - 0.2) < 1e-6


def test_by_default_it_waits_a_second_and_a_half(monkeypatch):
    keyboard = FakeKeyboard(monkeypatch, {VK_LSHIFT: 1.4})
    assert keys.send_copy() is True and keyboard.sent == COPY
    assert abs(keyboard.now - 1.4) < 1e-6


def test_a_key_still_held_after_the_wait_means_nothing_is_sent(monkeypatch):
    # A key-up injected for a key the person still holds makes Windows treat it as up, and the keyboard's own repeat
    # of Space then types spaces over the selection.
    keyboard = FakeKeyboard(monkeypatch, {VK_RCONTROL: NEVER, VK_LSHIFT: NEVER, VK_SPACE: NEVER, VK_RMENU: 0.1})
    assert keys.send_copy(wait_release=0.6) is False
    assert keyboard.sent == []
    assert abs(keyboard.now - 0.6) < 1e-6


@pytest.mark.parametrize("vk", MODIFIERS)
def test_every_modifier_on_either_side_is_waited_for(monkeypatch, vk):
    keyboard = FakeKeyboard(monkeypatch, {vk: NEVER})
    assert keys.send_copy(wait_release=0.0) is False and keyboard.sent == []


def test_the_keys_waited_for_are_the_shortcuts_own(monkeypatch):
    held = keys.held_keys("ctrl+alt+f9")
    keyboard = FakeKeyboard(monkeypatch, {VK_SPACE: NEVER, VK_F9: 0.3})
    assert keys.send_copy(wait_release=1.0, held=held) is True  # Space is not this shortcut's key: not waited for
    assert abs(keyboard.now - 0.3) < 1e-6 and keyboard.sent == COPY


def test_held_keys_are_every_modifier_and_the_shortcuts_key():
    assert keys.held_keys("ctrl+alt+f9") == MODIFIERS + (VK_F9,)
    assert keys.held_keys("ctrl+shift+space") == MODIFIERS + (VK_SPACE,)
    with pytest.raises(ValueError):
        keys.held_keys("ctrl+banana")


def test_input_records_have_the_size_windows_expects():
    assert ctypes.sizeof(keys.INPUT) == (40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28)


def test_input_records_carry_key_up_and_extended_flags():
    records = keys._inputs([(VK_RCONTROL, False), (VK_C, True)])
    assert [r.type for r in records] == [1, 1]  # INPUT_KEYBOARD
    assert records[0].ki.wVk == VK_RCONTROL and records[0].ki.dwFlags == 0x0002 | 0x0001  # KEYUP | EXTENDEDKEY
    assert records[1].ki.wVk == VK_C and records[1].ki.dwFlags == 0
    assert records[1].ki.wScan == 0x2E  # the scan code of C, for windows that read scan codes


VK_INSERT = 0x2D
INSERT = [(VK_CONTROL, True), (VK_INSERT, True), (VK_INSERT, False), (VK_CONTROL, False)]


def test_send_copy_sends_ctrl_c_unless_told_otherwise(monkeypatch):
    keyboard = FakeKeyboard(monkeypatch, {})
    keys.send_copy(chord="ctrl+c")
    assert keyboard.sent == COPY


def test_send_copy_can_send_ctrl_insert(monkeypatch):
    keyboard = FakeKeyboard(monkeypatch, {VK_LSHIFT: 0.1})  # Shift+Insert would be paste: it is waited for
    assert keys.send_copy(wait_release=0.5, chord="ctrl+insert") is True
    assert keyboard.sent == INSERT


def test_send_copy_refuses_another_chord(monkeypatch):
    keyboard = FakeKeyboard(monkeypatch, {})
    with pytest.raises(ValueError):
        keys.send_copy(chord="ctrl+v")
    assert keyboard.sent == []


def test_insert_is_sent_as_the_dedicated_key_not_the_keypad_one():
    assert keys._inputs([(VK_INSERT, True)])[0].ki.dwFlags == 0x0001  # EXTENDEDKEY


class FakeInsert:
    """Stands in for the SendInput call itself: the first call stops after `cut` records, later calls take everything."""

    def __init__(self, monkeypatch, cut: int) -> None:
        self.cut = cut
        self.calls: list[list[tuple[int, bool]]] = []
        monkeypatch.setattr(keys, "_insert", self)

    def __call__(self, records) -> int:
        self.calls.append([(r.ki.wVk, not r.ki.dwFlags & 0x0002) for r in records])
        return self.cut if len(self.calls) == 1 else len(records)


def test_a_cut_after_ctrl_and_c_went_down_releases_both_before_raising(monkeypatch):
    insert = FakeInsert(monkeypatch, cut=2)
    with pytest.raises(OSError):
        keys._send_input(COPY)
    assert insert.calls == [COPY, [(VK_C, False), (VK_CONTROL, False)]]


def test_a_cut_after_c_went_up_releases_ctrl(monkeypatch):
    insert = FakeInsert(monkeypatch, cut=3)
    with pytest.raises(OSError):
        keys._send_input(INSERT)
    assert insert.calls[1:] == [[(VK_CONTROL, False)]]


def test_a_cut_before_anything_went_down_sends_nothing_more(monkeypatch):
    insert = FakeInsert(monkeypatch, cut=0)
    with pytest.raises(OSError):
        keys._send_input(COPY)
    assert len(insert.calls) == 1


def test_a_complete_send_sends_once(monkeypatch):
    insert = FakeInsert(monkeypatch, cut=4)
    keys._send_input(COPY)
    assert insert.calls == [COPY]


# The listener's thread with Win32 faked: what start and stop do when the thread misbehaves.

class FakeUser32:
    def __init__(self, register: bool = True, post: bool = True, peek=None) -> None:
        self.register, self.post, self.peek = register, post, peek
        self.quit = threading.Event()
        self.unregistered = False

    def PeekMessageW(self, *args):
        if self.peek:
            self.peek()
        return 0

    def RegisterHotKey(self, *args):
        return int(self.register)

    def UnregisterHotKey(self, *args):
        self.unregistered = True
        return 1

    def GetMessageW(self, *args):
        self.quit.wait(5)
        return 0

    def PostThreadMessageW(self, *args):
        if not self.post:
            return 0
        self.quit.set()
        return 1


def test_start_and_stop_with_a_working_thread(monkeypatch):
    user32 = FakeUser32()
    monkeypatch.setattr(keys, "_user32", user32)
    listener = HotkeyListener("ctrl+alt+f9", lambda: None)
    listener.start()
    thread = listener._thread
    listener.stop()
    assert not thread.is_alive() and user32.unregistered


def test_start_raises_hotkey_taken_when_registration_is_refused(monkeypatch):
    monkeypatch.setattr(keys, "_user32", FakeUser32(register=False))
    with pytest.raises(HotkeyTaken):
        HotkeyListener("ctrl+alt+f9", lambda: None).start()


def test_an_error_while_setting_up_reaches_the_caller_of_start(monkeypatch):
    def broken():
        raise RuntimeError("no message queue")

    monkeypatch.setattr(keys, "_user32", FakeUser32(peek=broken))
    listener = HotkeyListener("ctrl+alt+f9", lambda: None)
    with pytest.raises(RuntimeError, match="no message queue"):
        listener.start()
    assert listener._thread is None


def test_start_gives_up_on_a_thread_that_never_answers(monkeypatch, caplog):
    release = threading.Event()
    user32 = FakeUser32(peek=lambda: release.wait(5))
    monkeypatch.setattr(keys, "_user32", user32)
    monkeypatch.setattr(keys, "_THREAD_TIMEOUT", 0.05)
    try:
        with pytest.raises(TimeoutError):
            HotkeyListener("ctrl+alt+f9", lambda: None).start()
        assert "did not answer" in caplog.text
    finally:
        release.set()
        user32.quit.set()


def test_stop_does_not_hang_when_the_quit_cannot_be_posted(monkeypatch, caplog):
    user32 = FakeUser32(post=False)
    monkeypatch.setattr(keys, "_user32", user32)
    monkeypatch.setattr(keys, "_THREAD_TIMEOUT", 0.05)
    listener = HotkeyListener("ctrl+alt+f9", lambda: None)
    listener.start()
    try:
        listener.stop()
        assert "could not be told to stop" in caplog.text
        assert "still running" in caplog.text
    finally:
        user32.quit.set()


class ThreadedUser32:
    """Win32 faked with a message queue per thread, as Windows has: a registration belongs to the thread that made it,
    and WM_HOTKEY and WM_QUIT reach only the thread they are posted to."""

    def __init__(self) -> None:
        import queue

        self._queue = queue.Queue
        self.queues: dict[int, object] = {}
        self.registered: list[tuple[int, int, int, int]] = []  # (thread, id, modifiers, key)
        self.unregistered: list[tuple[int, int]] = []  # (thread, id)
        self._lock = threading.Lock()

    def _mine(self, thread: int):
        with self._lock:
            return self.queues.setdefault(thread, self._queue())

    def PeekMessageW(self, *args):
        self._mine(threading.get_native_id())
        return 0

    def RegisterHotKey(self, window, hotkey_id, modifiers, key):
        self.registered.append((threading.get_native_id(), hotkey_id, modifiers, key))
        return 1

    def UnregisterHotKey(self, window, hotkey_id):
        self.unregistered.append((threading.get_native_id(), hotkey_id))
        return 1

    def GetMessageW(self, message, *args):
        kind, parameter = self._mine(threading.get_native_id()).get(timeout=5)
        message._obj.message, message._obj.wParam = kind, parameter
        return 0 if kind == 0x0012 else 1  # WM_QUIT ends the loop

    def PostThreadMessageW(self, thread, kind, parameter, extra):
        self._mine(thread).put((kind, parameter))
        return 1


def test_two_listeners_live_in_one_process_each_with_its_own_combination(monkeypatch):
    user32 = ThreadedUser32()
    monkeypatch.setattr(keys, "_user32", user32)
    presses = []
    reading = HotkeyListener("ctrl+shift+space", lambda: presses.append("reading"))
    fixing = HotkeyListener("ctrl+alt+f", lambda: presses.append("fixing"))
    reading.start()
    fixing.start()
    threads = (reading._thread, fixing._thread)
    try:
        assert reading._thread_id != fixing._thread_id
        assert sorted((thread, modifiers, key) for thread, _, modifiers, key in user32.registered) == sorted([
            (reading._thread_id, MOD_CONTROL | MOD_SHIFT | MOD_NOREPEAT, VK_SPACE),
            (fixing._thread_id, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, ord("F"))])
        ids = {thread: hotkey_id for thread, hotkey_id, _, _ in user32.registered}
        # Two ids, so nothing rests on how Windows pairs a thread with a NULL window's ids.
        assert ids[reading._thread_id] != ids[fixing._thread_id]
        user32.PostThreadMessageW(fixing._thread_id, 0x0312, ids[fixing._thread_id], 0)
        user32.PostThreadMessageW(reading._thread_id, 0x0312, ids[reading._thread_id], 0)
        for _ in range(200):
            if len(presses) == 2:
                break
            time.sleep(0.01)
        assert sorted(presses) == ["fixing", "reading"]
    finally:
        reading.stop()
        fixing.stop()
    assert not any(thread.is_alive() for thread in threads)
    assert sorted(user32.unregistered) == sorted(ids.items())  # each gave its own back, on its own thread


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
        assert _user32.PostThreadMessageW(listener._thread_id, WM_HOTKEY, listener._id, 0)
        assert _user32.PostThreadMessageW(listener._thread_id, WM_HOTKEY, listener._id, 0)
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


NAMED = {"space": 0x20, "enter": 0x0D, "tab": 0x09, "esc": 0x1B, "backspace": 0x08, "insert": 0x2D, "delete": 0x2E,
         "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22, "left": 0x25, "up": 0x26, "right": 0x27,
         "down": 0x28}


def test_every_key_parse_combo_reads_has_its_name_back_from_its_virtual_key():
    every = {**{chr(c).lower(): c for c in range(ord("A"), ord("Z") + 1)},
             **{chr(c): c for c in range(ord("0"), ord("9") + 1)},
             **{f"f{n}": 0x70 + n - 1 for n in range(1, 25)}, **NAMED}
    for name, vk in every.items():
        assert keys.key_name(vk) == name and parse_combo(f"alt+{name}")[1] == vk
    named = {vk for vk in range(256) if keys.key_name(vk) is not None}
    assert named == set(every.values())


@pytest.mark.parametrize("vk", [0x60, 0x6A, 0xBA, 0x10, 0x11, 0x12, VK_LWIN, 0x14, 0x90, 0x00])
def test_a_virtual_key_parse_combo_does_not_read_has_no_name(vk):
    assert keys.key_name(vk) is None  # the keypad's digits, its *, a ; key, the modifiers, Caps Lock, Num Lock


def test_the_windows_key_is_down_when_either_of_its_two_is(monkeypatch):
    down = set()
    monkeypatch.setattr(keys, "_key_is_down", lambda vk: vk in down)
    assert not keys.windows_key_down()
    down.add(0x5C)  # the right one
    assert keys.windows_key_down()

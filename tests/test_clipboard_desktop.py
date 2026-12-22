"""The real clipboard and the real power setting of this process. Whatever was on the clipboard is put back at the end."""

import ctypes
from ctypes import wintypes

import pytest

from sloth.win import clipboard, power

pytestmark = pytest.mark.desktop

CF_UNICODETEXT = 13


@pytest.fixture(autouse=True)
def keep_the_clipboard():
    saved = clipboard.snapshot()
    try:
        yield
    finally:
        clipboard.restore(saved)


def _text(value: str) -> list[tuple[int, bytes]]:
    return [(CF_UNICODETEXT, (value + "\0").encode("utf-16-le"))]


def test_snapshot_and_restore_bring_the_first_text_back():
    clipboard.restore(_text("primeiro texto, com acentuação"))
    saved = clipboard.snapshot()
    assert CF_UNICODETEXT in [fmt for fmt, _ in saved]
    clipboard.restore(_text("segundo"))
    assert clipboard.read_text() == "segundo"
    before = clipboard.sequence_number()
    clipboard.restore(saved)
    assert clipboard.sequence_number() != before
    assert clipboard.read_text() == "primeiro texto, com acentuação"


def test_restore_marks_the_content_as_not_for_history():
    clipboard.restore(_text("fora do histórico"))
    exclude = ctypes.WinDLL("user32").RegisterClipboardFormatW("ExcludeClipboardContentFromMonitorProcessing")
    assert (exclude, b"\0\0\0\0") in [(fmt, data[:4]) for fmt, data in clipboard.snapshot()]


def test_empty_snapshot_empties_the_clipboard():
    clipboard.restore(_text("algo"))
    clipboard.restore([])
    assert clipboard.read_text() is None
    assert clipboard.snapshot() == []


def test_read_html_returns_the_payload():
    html_format = ctypes.WinDLL("user32").RegisterClipboardFormatW("HTML Format")
    payload = "Version:0.9\r\nStartHTML:0\r\n<html><body><!--StartFragment--><p>Olá</p><!--EndFragment--></body></html>"
    clipboard.restore([(html_format, payload.encode("utf-8") + b"\0")] + _text("Olá"))
    assert clipboard.read_html() == payload.encode("utf-8")
    assert clipboard.read_text() == "Olá"


def test_never_throttle_is_accepted_and_reads_back():
    assert power.never_throttle() is True

    class State(ctypes.Structure):
        _fields_ = [("Version", wintypes.DWORD), ("ControlMask", wintypes.DWORD), ("StateMask", wintypes.DWORD)]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.GetProcessInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel32.GetProcessInformation.restype = wintypes.BOOL
    state = State(Version=1)
    assert kernel32.GetProcessInformation(kernel32.GetCurrentProcess(), 4, ctypes.byref(state), ctypes.sizeof(state))
    assert (state.ControlMask, state.StateMask) == (1, 0)

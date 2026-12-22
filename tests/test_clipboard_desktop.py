"""The real clipboard and the real power setting of this process. Whatever was on the clipboard is put back at the end."""

import ctypes
import logging
import struct
from ctypes import wintypes
from pathlib import Path

import pytest

from sloth.win import clipboard, power

pytestmark = pytest.mark.desktop

CF_DIB = 8
CF_UNICODETEXT = 13
CF_HDROP = 15


@pytest.fixture(autouse=True)
def keep_the_clipboard():
    saved = clipboard.snapshot()
    try:
        yield
    finally:
        clipboard.restore(saved)


def _text(value: str) -> list[tuple[int, bytes]]:
    return [(CF_UNICODETEXT, (value + "\0").encode("utf-16-le"))]


def test_snapshot_and_restore_bring_the_first_text_back(caplog):
    caplog.set_level(logging.WARNING, logger="sloth.win.clipboard")
    clipboard.restore(_text("primeiro texto, com acentuação"))
    saved = clipboard.snapshot()
    assert CF_UNICODETEXT in [fmt for fmt, _ in saved]
    clipboard.restore(_text("segundo"))
    assert clipboard.read_text() == "segundo"
    before = clipboard.sequence_number()
    clipboard.restore(saved)
    assert clipboard.sequence_number() != before
    assert clipboard.read_text() == "primeiro texto, com acentuação"
    # The clipboard is opened with no owner window: this says SetClipboardData took every format all the same.
    assert caplog.records == []


def _round_trip(fmt: int, data: bytes) -> None:
    """Put one format, keep it, replace it with text, put it back, and find the same bytes."""
    clipboard.restore([(fmt, data)])
    saved = clipboard.snapshot()
    kept = dict(saved)[fmt]
    assert kept[: len(data)] == data
    clipboard.restore(_text("outra coisa"))
    assert fmt not in dict(clipboard.snapshot())
    clipboard.restore(saved)
    assert dict(clipboard.snapshot())[fmt] == kept


def test_an_image_survives_a_round_trip():
    header = struct.pack("<IiiHHIIiiII", 40, 1, 1, 1, 32, 0, 4, 0, 0, 0, 0)  # BITMAPINFOHEADER, 1x1, 32 bits, BI_RGB
    _round_trip(CF_DIB, header + b"\x10\x20\x30\x00")


def test_copied_files_survive_a_round_trip():
    dropfiles = struct.pack("<IiiII", 20, 0, 0, 0, 1)  # pFiles at 20, pt (0, 0), fNC 0, fWide 1
    _round_trip(CF_HDROP, dropfiles + (str(Path(__file__).resolve()) + "\0\0").encode("utf-16-le"))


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

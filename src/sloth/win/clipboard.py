"""The Windows clipboard: keep what is on it, put it back without entering clipboard history, and read a copy's HTML and text."""

import ctypes
import logging
import time
from collections.abc import Iterator
from contextlib import contextmanager
from ctypes import wintypes

_log = logging.getLogger(__name__)
_user32 = ctypes.WinDLL("user32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

_user32.OpenClipboard.argtypes = [wintypes.HWND]
_user32.OpenClipboard.restype = wintypes.BOOL
_user32.CloseClipboard.argtypes = []
_user32.CloseClipboard.restype = wintypes.BOOL
_user32.EmptyClipboard.argtypes = []
_user32.EmptyClipboard.restype = wintypes.BOOL
_user32.EnumClipboardFormats.argtypes = [wintypes.UINT]
_user32.EnumClipboardFormats.restype = wintypes.UINT
_user32.GetClipboardData.argtypes = [wintypes.UINT]
_user32.GetClipboardData.restype = wintypes.HANDLE
_user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
_user32.SetClipboardData.restype = wintypes.HANDLE
_user32.RegisterClipboardFormatW.argtypes = [wintypes.LPCWSTR]
_user32.RegisterClipboardFormatW.restype = wintypes.UINT
_user32.GetClipboardSequenceNumber.argtypes = []
_user32.GetClipboardSequenceNumber.restype = wintypes.DWORD
_kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
_kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
_kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
_kernel32.GlobalFree.restype = wintypes.HGLOBAL
_kernel32.GlobalSize.argtypes = [wintypes.HGLOBAL]
_kernel32.GlobalSize.restype = ctypes.c_size_t
_kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
_kernel32.GlobalLock.restype = ctypes.c_void_p
_kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
_kernel32.GlobalUnlock.restype = wintypes.BOOL

CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002
# Formats whose data is a GDI or other handle rather than memory: CF_BITMAP, CF_METAFILEPICT, CF_PALETTE, CF_ENHMETAFILE.
# CF_DIB, CF_DIBV5 and CF_HDROP are memory, and Windows makes the bitmap again from the DIB, so an image survives.
_HANDLE_FORMATS = {2, 3, 9, 14}
_OPEN_STEP = 0.01  # seconds between attempts to open the clipboard
_OPEN_ATTEMPTS = 26  # the first one and then every 10 ms for 250 ms
_NOT_FOR_HISTORY = "ExcludeClipboardContentFromMonitorProcessing"


class ClipboardBusy(OSError):
    """Another program kept the clipboard open for longer than we wait."""


class ClipboardRefused(ClipboardBusy):
    """The clipboard was emptied for a restore and took none of the formats back. A kind of busy, so it is retried."""


def _is_plain_memory(fmt: int) -> bool:
    # 0x0080-0x0083 and 0x008E are the owner-display formats; 0x0200-0x03FF are private and GDI-object formats.
    return fmt not in _HANDLE_FORMATS and not 0x0080 <= fmt <= 0x0083 and fmt != 0x008E and not 0x0200 <= fmt <= 0x03FF


@contextmanager
def _opened() -> Iterator[None]:
    for attempt in range(_OPEN_ATTEMPTS):
        if _user32.OpenClipboard(None):
            break
        if attempt < _OPEN_ATTEMPTS - 1:
            time.sleep(_OPEN_STEP)
    else:
        raise ClipboardBusy(ctypes.get_last_error(), "the clipboard is held open by another program")
    try:
        yield
    finally:
        _user32.CloseClipboard()


def _read(fmt: int) -> bytes | None:
    """The memory behind one format, with the clipboard already open; None when it is absent or cannot be read."""
    handle = _user32.GetClipboardData(fmt)
    if not handle:
        return None
    size = _kernel32.GlobalSize(handle)
    pointer = _kernel32.GlobalLock(handle)
    if not pointer:
        return None
    try:
        return ctypes.string_at(pointer, size)
    finally:
        _kernel32.GlobalUnlock(handle)


def _put(fmt: int, data: bytes) -> int:
    """Hands one format to the clipboard, already open and emptied: 0 when it was taken, else the Win32 error.

    The memory is the system's once this succeeds, and is freed here when it does not.
    """
    handle = _kernel32.GlobalAlloc(GMEM_MOVEABLE, max(len(data), 1))
    if not handle:
        return ctypes.get_last_error() or -1
    pointer = _kernel32.GlobalLock(handle)
    if not pointer:
        error = ctypes.get_last_error() or -1
        _kernel32.GlobalFree(handle)
        return error
    ctypes.memmove(pointer, data, len(data))
    _kernel32.GlobalUnlock(handle)
    if not _user32.SetClipboardData(fmt, handle):
        error = ctypes.get_last_error() or -1
        _kernel32.GlobalFree(handle)
        return error
    return 0


def sequence_number() -> int:
    """Changes every time anything is put on the clipboard. Needs no opening, so it never waits."""
    return _user32.GetClipboardSequenceNumber()


def snapshot() -> list[tuple[int, bytes]]:
    """Every format whose data is plain memory, in the clipboard's order. A format that cannot be read is left out."""
    saved = []
    with _opened():
        fmt = 0
        while fmt := _user32.EnumClipboardFormats(fmt):
            if _is_plain_memory(fmt) and (data := _read(fmt)) is not None:
                saved.append((fmt, data))
    return saved


def restore(saved: list[tuple[int, bytes]]) -> None:
    """Empties the clipboard and puts each saved format back, marked so clipboard history does not take it in again."""
    not_for_history = _user32.RegisterClipboardFormatW(_NOT_FOR_HISTORY)
    with _opened():
        if not _user32.EmptyClipboard():
            raise ClipboardBusy(ctypes.get_last_error(), "the clipboard could not be emptied")
        wanted = [(fmt, data) for fmt, data in saved if fmt != not_for_history]
        accepted = 0
        for fmt, data in wanted:
            if error := _put(fmt, data):  # a format Windows will not take back is skipped; the others still go
                _log.warning("the clipboard refused format %#06x (%d bytes) on restore, error %d", fmt, len(data), error)
            else:
                accepted += 1
        if wanted and not accepted:
            # Emptied and nothing put back: the person's clipboard is gone unless the caller tries again.
            raise ClipboardRefused(-1, f"the clipboard took none of the {len(wanted)} formats being put back")
        if saved:
            _put(not_for_history, b"\0\0\0\0")


def read_html() -> bytes | None:
    """The "HTML Format" payload, header included, up to its terminating zero; None when the copy had no HTML."""
    html_format = _user32.RegisterClipboardFormatW("HTML Format")
    with _opened():
        data = _read(html_format)
    return None if data is None else data.split(b"\0", 1)[0]


def read_text() -> str | None:
    """The Unicode text, up to its terminating zero; None when the clipboard holds no text."""
    with _opened():
        data = _read(CF_UNICODETEXT)
    if data is None:
        return None
    return data[: len(data) // 2 * 2].decode("utf-16-le", errors="replace").split("\0", 1)[0]

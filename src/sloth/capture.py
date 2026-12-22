"""Getting the selection without the person copying it: copy it ourselves, read it, and give the clipboard back."""

import logging
import time
from dataclasses import dataclass

_log = logging.getLogger(__name__)
_POLL = 0.01  # seconds between looks at the clipboard's sequence number
_RESTORE_ATTEMPTS = 4  # each one waits up to 250 ms for the clipboard, about 1 s in all


@dataclass(frozen=True, slots=True)
class Captured:
    html: bytes | None  # the "HTML Format" payload, header included, when the window copied HTML
    text: str


def capture_selection(clipboard=None, send_copy=None, wait: float = 0.5, sleep=time.sleep) -> Captured | None:
    """The selection in the foreground window, or None when nothing was selected or the clipboard could not be used.

    What was on the clipboard before is put back whenever the copy happened, and is never touched when it did not.
    `sleep` is also the clock of the wait: the time slept is counted, the system clock is not read.
    """
    if clipboard is None:
        from sloth.win import clipboard
    if send_copy is None:
        from sloth.win.keys import send_copy
    from sloth.win.clipboard import ClipboardBusy

    try:
        saved = clipboard.snapshot()
        before = clipboard.sequence_number()
    except ClipboardBusy:
        return None
    try:
        send_copy()
    except OSError:
        _log.warning("the copy could not be sent", exc_info=True)  # a part of it may still have arrived: look anyway
    if not _changed(clipboard, before, wait, sleep):
        return None

    try:
        html, text = clipboard.read_html(), clipboard.read_text()
    except ClipboardBusy:
        return None
    finally:
        _restore(clipboard, saved, ClipboardBusy)
    if not text or not text.strip():
        return None
    return Captured(html=html, text=text)


def _changed(clipboard, before: int, wait: float, sleep) -> bool:
    steps = round(wait / _POLL)
    for step in range(steps + 1):
        if clipboard.sequence_number() != before:
            return True
        if step < steps:
            sleep(_POLL)
    return False


def _restore(clipboard, saved: list[tuple[int, bytes]], busy: type[Exception]) -> None:
    """Puts back what was there. Leaving the selection on the clipboard is the worse failure, so this tries longer."""
    for _ in range(_RESTORE_ATTEMPTS):
        try:
            clipboard.restore(saved)
            return
        except busy:
            continue
    _log.warning("the clipboard stayed busy: what was on it before the copy could not be put back")

"""Getting the selection without the person copying it: copy it ourselves, read it, and give the clipboard back."""

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

_log = logging.getLogger(__name__)
_POLL = 0.01  # seconds between looks at the clipboard's sequence number while waiting for the copy
_GRACE_POLL = 0.05  # the same, while watching for a copy that arrives after the wait
_RESTORE_ATTEMPTS = 4  # each one waits up to 250 ms for the clipboard, about 1 s in all


@dataclass(frozen=True, slots=True)
class Captured:
    html: bytes | None  # the "HTML Format" payload, header included, when the window copied HTML
    text: str


def _in_background(work: Callable[[], None]) -> None:
    threading.Thread(target=work, name="sloth-late-copy", daemon=True).start()


def capture_selection(clipboard=None, send_copy=None, wait: float = 0.5, sleep=time.sleep, grace: float = 1.0,
                      spawn: Callable[[Callable[[], None]], None] = _in_background, watch_sleep=time.sleep) -> Captured | None:
    """The selection in the foreground window, or None when nothing was selected or the clipboard could not be used.

    What was on the clipboard before is put back whenever the copy happened, and is never touched when it did not.
    `sleep` is also the clock of the wait: the time slept is counted, the system clock is not read. A copy that lands
    after the wait is never read, and for `grace` seconds more a watch handed to `spawn`, on `watch_sleep`, puts the
    clipboard back under it.
    """
    if clipboard is None:
        from sloth.win import clipboard
    if send_copy is None:
        from sloth.win.keys import send_copy
    from sloth.win.clipboard import ClipboardBusy

    _LateCopy.cancel_pending()  # its clipboard is the one this capture is about to keep, and this copy is not its own
    try:
        # The snapshot comes first, and the order carries weight: reading every format makes a delayed-rendered one
        # render, which can itself move the sequence number. Taken after the number, that render would look like
        # the copy arriving, and what was already on the clipboard would be read aloud as the selection.
        saved = clipboard.snapshot()
        before = clipboard.sequence_number()
    except ClipboardBusy:
        return None
    try:
        send_copy()
    except OSError:
        _log.warning("the copy could not be sent", exc_info=True)  # a part of it may still have arrived: look anyway
    if not _changed(clipboard, before, wait, sleep):
        # A slow window (a large selection in Word or Excel, a remote desktop, a busy Electron app) may still copy
        # after the wait. Nothing is read then, but its copy would leave the clipboard holding the selection instead
        # of what was copied before, and nothing would ever put that back. So the watch does.
        _LateCopy.watch(clipboard, saved, before, grace, spawn, watch_sleep, ClipboardBusy)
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


_watch_lock = threading.Lock()  # held while a watch decides and restores, and while a new capture cancels it


class _LateCopy:
    """Watches, for a short while after a capture gave up, for its copy arriving late, and puts the snapshot back.

    It never reads the clipboard's content: a copy that came too late is not read aloud. At most one is pending; a new
    capture cancels it first, because the new capture's own copy would otherwise look to it like the late one.
    """

    _pending: "_LateCopy | None" = None

    def __init__(self, clipboard, saved, before: int, grace: float, sleep, busy: type[Exception]) -> None:
        self._clipboard, self._saved, self._before = clipboard, saved, before
        self._grace, self._sleep, self._busy = grace, sleep, busy
        self._cancelled = False

    @classmethod
    def watch(cls, clipboard, saved, before: int, grace: float, spawn, sleep, busy: type[Exception]) -> None:
        late = cls(clipboard, saved, before, grace, sleep, busy)
        with _watch_lock:
            cls._pending = late
        spawn(late._run)

    @classmethod
    def cancel_pending(cls) -> None:
        with _watch_lock:
            if cls._pending is not None:
                cls._pending._cancelled = True
                cls._pending = None

    def _run(self) -> None:
        try:
            for _ in range(round(self._grace / _GRACE_POLL)):
                self._sleep(_GRACE_POLL)
                with _watch_lock:
                    if self._cancelled:
                        return
                    if self._clipboard.sequence_number() != self._before:
                        _restore(self._clipboard, self._saved, self._busy)
                        return
        except Exception:
            _log.exception("the watch for a late copy failed")
        finally:
            with _watch_lock:
                if _LateCopy._pending is self:
                    _LateCopy._pending = None

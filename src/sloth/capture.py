"""Getting the selection without the person copying it: copy it ourselves, read it, and give the clipboard back. When
the window in front answers nothing to our copy and had just copied the selection by itself, that copy is read."""

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

_log = logging.getLogger(__name__)
_POLL = 0.01  # seconds between looks at the clipboard's sequence number while waiting for the copy
_GRACE_POLL = 0.05  # the same, while watching for a copy that arrives after the wait
_RESTORE_ATTEMPTS = 4  # each one waits up to 250 ms for the clipboard, about 1 s in all
# How long a press waits for the window's copy to land. A reading starts as soon as it lands, so the length is paid
# only by a press that copies nothing. For some minutes on 2026-12-23 it was 1.5 s, on the guess that Claude Code in a
# WSL terminal copied too late; the log line below showed no copy landing in 2.5 s there, so the guess was wrong and
# the wait is what it was. What that program needs is `last_copy`.
_WAIT = 0.5
# How long before a press another program's copy still counts as the selection, in seconds. A choice, not a
# measurement: long enough to select, look at the screen and press; short enough that a press on nothing does not
# read aloud something copied for another purpose a while ago.
_RECENT = 30.0


@dataclass(frozen=True, slots=True)
class Captured:
    html: bytes | None  # the "HTML Format" payload, header included, when the window copied HTML
    text: str


def _in_background(work: Callable[[], None]) -> None:
    threading.Thread(target=work, name="sloth-late-copy", daemon=True).start()


class _NamingOurWrites:
    """The clipboard, with every write of ours named to `last_copy`, so that putting the clipboard back is never taken
    for a copy somebody made. Everything else is the clipboard's own."""

    def __init__(self, clipboard, last_copy) -> None:
        self._clipboard = clipboard
        self._last_copy = last_copy

    def __getattr__(self, name: str):
        return getattr(self._clipboard, name)

    def restore(self, saved: list[tuple[int, bytes]]) -> None:
        try:
            self._clipboard.restore(saved)
        finally:
            # Also when it failed half way: whatever number the clipboard has now is not a copy to read later.
            self._last_copy.mine(self._clipboard.sequence_number())


def capture_selection(clipboard=None, send_copy=None, wait: float = _WAIT, sleep=time.sleep, grace: float = 1.0,
                      spawn: Callable[[Callable[[], None]], None] = _in_background, watch_sleep=time.sleep,
                      last_copy=None) -> Captured | None:
    """The selection in the foreground window, or None when nothing was selected or the clipboard could not be used.

    What was on the clipboard before is put back whenever the copy happened, and is never touched when it did not.
    A `send_copy` that returns False sent nothing (the shortcut was still held): then nothing is waited for or watched.
    `sleep` is also the clock of the wait: the time slept is counted, the system clock is not read. A copy that lands
    after the wait is never read, and for `grace` seconds more a watch handed to `spawn`, on `watch_sleep`, puts the
    clipboard back under it. A capture that reads while an earlier press's copy is still in flight watches as well.

    `last_copy` (a `sloth.last_copy.LastCopy`) knows when another program last changed the clipboard. With it, a press
    whose chord copies nothing reads what is on the clipboard when that change is no older than `_RECENT` seconds at
    the press: a program that copies the selection by itself and answers nothing to the chord. The clipboard is then
    left as it is, since nothing of ours went on it.
    """
    if clipboard is None:
        from sloth.win import clipboard
    if send_copy is None:
        from sloth.win.keys import send_copy
    from sloth.win.clipboard import ClipboardBusy

    copied_before: float | None = None  # how long before this press another program changed the clipboard
    if last_copy is not None:
        last_copy.look()  # the watch looks twice a second: a copy made just before the press may not have been seen
        copied_before = last_copy.age()
        clipboard = _NamingOurWrites(clipboard, last_copy)

    # An earlier press may still have a copy in flight. What already landed of it is put back now, before this capture
    # keeps the clipboard as it finds it; what has not landed yet is counted, so this capture's watch covers it too.
    in_flight = _LateCopy.settle_pending()
    try:
        # The snapshot comes first, and the order carries weight: reading every format makes a delayed-rendered one
        # render, which can itself move the sequence number. Taken after the number, that render would look like
        # the copy arriving, and what was already on the clipboard would be read aloud as the selection.
        saved = clipboard.snapshot()
        before = clipboard.sequence_number()
    except ClipboardBusy:
        _hand_on(in_flight, clipboard, grace, spawn, watch_sleep, ClipboardBusy)
        return None
    try:
        sent = send_copy()
    except OSError:
        _log.warning("the copy could not be sent", exc_info=True)  # a part of it may still have arrived: look anyway
        sent = None
    if sent is False:
        # The shortcut was still held, so no key reached the window: no copy of this press can land. (A send_copy that
        # returns None, as older ones did, counts as sent.)
        _hand_on(in_flight, clipboard, grace, spawn, watch_sleep, ClipboardBusy)
        return None
    copies = 1 + (in_flight.copies if in_flight else 0)
    # How long the copy took is logged, never what was copied: it is what tells, afterwards, a window that copied
    # nothing from one that copied too late.
    took = _time_to_change(clipboard, before, wait, sleep)
    if took is None:
        _log.info("no copy landed within %d ms", round(wait * 1000))  # what is read then, if anything, is said below
    else:
        _log.info("the copy landed after %d ms", round(took * 1000))
    if took is None:
        # A slow window (a large selection in Word or Excel, a remote desktop, a busy Electron app) may still copy
        # after the wait. Nothing is read then, but its copy would leave the clipboard holding the selection instead
        # of what was copied before, and nothing would ever put that back. So the watch does.
        _LateCopy.watch(clipboard, saved, before, copies, grace, spawn, watch_sleep, ClipboardBusy)
        if copied_before is None or copied_before > _RECENT:
            return None
        # The window copied nothing, and another program changed the clipboard a moment before the press: that is the
        # selection, copied by the program itself. The watch above still puts this back under a copy that comes late.
        _log.info("nothing was copied by the chord: what was copied %d s before the press is read", copied_before)
        try:
            html, text = clipboard.read_html(), clipboard.read_text()
        except ClipboardBusy:
            return None
        return Captured(html=html, text=text) if text and text.strip() else None

    try:
        html, text = clipboard.read_html(), clipboard.read_text()
    except ClipboardBusy:
        return None
    finally:
        _restore(clipboard, saved, ClipboardBusy)
        if copies > 1:
            # Two copies were in flight and one has landed. The other, likely this press's own from a window that was
            # slow once already, may land later or never. The watch waits `grace` seconds for it either way, and when
            # it never comes that is what the watch costs: a copy the person makes in that time is put back under
            # them. Only here is a reading followed by a watch; after an ordinary one it would undo the person's next
            # copy of their own.
            _LateCopy.watch(clipboard, saved, clipboard.sequence_number(), copies - 1, grace, spawn, watch_sleep,
                            ClipboardBusy)
    if not text or not text.strip():
        return None
    return Captured(html=html, text=text)


def _hand_on(in_flight: "_LateCopy | None", clipboard, grace: float, spawn, watch_sleep, busy: type[Exception]) -> None:
    """A capture that gives up before copying hands an earlier press's watch on rather than dropping it."""
    if in_flight:
        _LateCopy.watch(clipboard, in_flight.saved, in_flight.before, in_flight.copies, grace, spawn, watch_sleep, busy)


def _time_to_change(clipboard, before: int, wait: float, sleep) -> float | None:
    """The seconds slept until the clipboard's sequence number moved, or None when it did not move within `wait`."""
    steps = round(wait / _POLL)
    for step in range(steps + 1):
        if clipboard.sequence_number() != before:
            return step * _POLL
        if step < steps:
            sleep(_POLL)
    return None


def _restore(clipboard, saved: list[tuple[int, bytes]], busy: type[Exception]) -> None:
    """Puts back what was there. Leaving the selection on the clipboard is the worse failure, so this tries longer."""
    for _ in range(_RESTORE_ATTEMPTS):
        try:
            clipboard.restore(saved)
            return
        except busy:
            continue
    _log.warning("the clipboard stayed busy: what was on it before the copy could not be put back")


# Held while a watch looks and puts back, while a capture settles the pending watch (cancels it and puts back what of
# it already landed), and while a watch is armed or forgotten.
_watch_lock = threading.Lock()


class _LateCopy:
    """Watches, for a short while after a capture, for copies still in flight, and puts the snapshot back under each.

    It never reads the clipboard's content: a copy that came too late is not read aloud. At most one is pending. A new
    capture settles it first: it puts back what has already landed, and takes over the count of what has not, because
    its own copy would otherwise look to the old watch like the late one.
    """

    _pending: "_LateCopy | None" = None

    def __init__(self, clipboard, saved, before: int, copies: int, grace: float, sleep, busy: type[Exception]) -> None:
        self.clipboard, self.saved, self.before, self.copies = clipboard, saved, before, copies
        self._grace, self._sleep, self._busy = grace, sleep, busy
        self._cancelled = False

    @classmethod
    def watch(cls, clipboard, saved, before: int, copies: int, grace: float, spawn, sleep,
              busy: type[Exception]) -> None:
        """Arms the watch for `copies` copies in flight. A watch that cannot be started is logged and forgotten."""
        late = cls(clipboard, saved, before, copies, grace, sleep, busy)
        with _watch_lock:
            cls._pending = late
        try:
            spawn(late._run)
        except Exception:
            _log.warning("the watch for a late copy could not be started", exc_info=True)
            with _watch_lock:
                if cls._pending is late:
                    cls._pending = None

    @classmethod
    def settle_pending(cls) -> "_LateCopy | None":
        """Stops the pending watch. Whatever of its copies already landed is put back first; the watch is returned
        when copies are still in flight, so the caller can take them over, and None when there are none."""
        with _watch_lock:
            late, cls._pending = cls._pending, None
            if late is None:
                return None
            late._cancelled = True
            late._put_back_what_landed()
            return late if late.copies > 0 else None

    def _put_back_what_landed(self) -> None:
        """With the lock held: one copy landed if the number moved. Its snapshot goes back, and the next copy is
        looked for from the number after that."""
        if self.clipboard.sequence_number() != self.before:
            _log.info("a copy landed after the wait and was put back unread")
            _restore(self.clipboard, self.saved, self._busy)
            self.copies -= 1
            self.before = self.clipboard.sequence_number()

    def _run(self) -> None:
        steps = round(self._grace / _GRACE_POLL)
        try:
            remaining = steps
            while remaining > 0:
                self._sleep(_GRACE_POLL)
                remaining -= 1
                with _watch_lock:
                    if self._cancelled:
                        return
                    copies = self.copies
                    self._put_back_what_landed()
                    if self.copies == 0:
                        return
                    if self.copies < copies:
                        remaining = steps  # the next copy in flight gets a grace of its own
        except Exception:
            _log.exception("the watch for a late copy failed")
        finally:
            with _watch_lock:
                if _LateCopy._pending is self:
                    _LateCopy._pending = None

"""Remembers when another program last changed the clipboard: only the moment, never what was copied.

Some programs copy the selection themselves and answer nothing to a copy chord. Claude Code's full-screen terminal
interface is the one this was written for: on 2026-12-23 a selection made in it, in a WSL tab of Windows Terminal, was
on the clipboard as soon as the mouse was let go, and the Ctrl+C sent after it changed nothing in the 2.5 s the log
covers. A press that copies nothing can then read what was copied a moment before, and has to know it was a moment
before: Windows keeps no time for the clipboard, only a number that moves at each change, so the number is looked at
twice a second and the moment it moved is kept.

A write of our own (putting the clipboard back after a reading) moves the number too, and is named with `mine` so it
is never taken for somebody's copy.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable


class LastCopy:
    def __init__(self, sequence_number: Callable[[], int], clock: Callable[[], float] = time.monotonic,
                 interval: float = 0.5) -> None:
        self._sequence_number = sequence_number
        self._clock = clock
        self._interval = interval
        self._lock = threading.Lock()
        self._seen: int | None = None  # the number at the last look
        self._changed_at: float | None = None  # when another program's change was found
        self._changed_sequence = 0  # the number that change left
        self._ours_up_to = 0  # every number up to this one was left by a write of our own
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def look(self) -> None:
        """One look at the number. The first one only learns it: what was copied before is of unknown age."""
        sequence = self._sequence_number()
        with self._lock:
            if self._seen is not None and sequence != self._seen and sequence > self._ours_up_to:
                self._changed_at, self._changed_sequence = self._clock(), sequence
            self._seen = sequence

    def mine(self, sequence: int) -> None:
        """The clipboard was just written by us and its number is now `sequence`: neither that change nor any before
        it is somebody's copy, even one a look had already found."""
        with self._lock:
            self._ours_up_to = max(self._ours_up_to, sequence)
            if self._changed_sequence <= sequence:
                self._changed_at = None

    def age(self) -> float | None:
        """Seconds since a look found the clipboard changed by another program, or None when none was seen."""
        with self._lock:
            return None if self._changed_at is None else self._clock() - self._changed_at

    def start(self) -> None:
        self.look()
        self._thread = threading.Thread(target=self._watch, name="sloth-last-copy", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join()

    def _watch(self) -> None:
        while not self._stop.wait(self._interval):
            self.look()

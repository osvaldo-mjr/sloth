"""Runs one reading at a time: synthesizes segments a few ahead of the sound, cuts it at once on stop, and unloads the engine after idle time."""

from __future__ import annotations

import logging
import queue
import threading
from typing import Any, Callable, Mapping, Sequence

import numpy as np

from sloth.speech.segments import Pause, Segment
from sloth.voice.engine import NothingToSay

AHEAD = 6
_POLL = 0.05
_NO_SOUND = np.zeros(0, dtype=np.float32)
_log = logging.getLogger(__name__)


def _daemon_timer(seconds: float, fn: Callable[[], None]) -> threading.Timer:
    """A timer that never keeps the process alive on its own."""
    timer = threading.Timer(seconds, fn)
    timer.daemon = True
    return timer


class _Reading:
    def __init__(self, previous: "_Reading | None") -> None:
        self.cancel = threading.Event()
        self.finished = False
        self.previous = previous
        self.thread: threading.Thread | None = None


class Reader:
    def __init__(
        self,
        engine: Any,
        player: Any,
        pauses_ms: Mapping[Pause, int],
        idle_seconds: float,
        on_error: Callable[[Exception], None] = lambda error: None,
        timer: Callable[[float, Callable[[], None]], Any] = _daemon_timer,
    ) -> None:
        self._engine = engine
        self._player = player
        self._pauses = pauses_ms
        self._idle_seconds = idle_seconds
        self._on_error = on_error
        self._make_timer = timer
        self._control = threading.Lock()  # guards everything below; never held while synthesizing or playing
        self._engine_lock = threading.Lock()  # serializes engine calls
        self._current: _Reading | None = None
        self._idle_timer: Any = None
        self._voice: str | None = None
        self._warm: threading.Thread | None = None
        self._down = False

    @property
    def reading(self) -> bool:
        with self._control:
            return self._active(self._current)

    @staticmethod
    def _active(reading: _Reading | None) -> bool:
        return reading is not None and not reading.finished and not reading.cancel.is_set()

    def start(self, segments: Sequence[Segment], speed: float) -> None:
        with self._control:
            if self._down:
                return
            self._cancel_idle()
            previous = self._current
            if previous is not None and not previous.finished:
                previous.cancel.set()
                self._player.stop()
            reading = _Reading(previous)
            self._current = reading
            reading.thread = threading.Thread(
                target=self._run, args=(reading, list(segments), speed), name="sloth-reading", daemon=True
            )
            reading.thread.start()

    def stop(self) -> None:
        with self._control:
            reading = self._current
            if reading is None or reading.finished:
                return
            reading.cancel.set()
            self._player.stop()
            self._arm_idle()

    def warm_up(self) -> None:
        with self._control:
            if self._down or (self._warm is not None and self._warm.is_alive()):
                return
            self._warm = threading.Thread(target=self._load, name="sloth-warm-up", daemon=True)
            self._warm.start()

    def set_voice(self, voice: str) -> None:
        self._voice = voice

    def shutdown(self) -> None:
        with self._control:
            self._down = True
            self._cancel_idle()
            reading = self._current
            if reading is not None and not reading.finished:
                reading.cancel.set()
                self._player.stop()
            warm = self._warm
        for thread in (reading.thread if reading else None, warm):
            if thread is not None:
                thread.join()
        with self._engine_lock:
            self._engine.unload()

    # --- idle timer (call with self._control held) ---

    def _cancel_idle(self) -> None:
        timer, self._idle_timer = self._idle_timer, None
        if timer is not None:
            timer.cancel()

    def _arm_idle(self) -> None:
        if self._idle_timer is not None or self._down:
            return
        made: list[Any] = []
        timer = self._make_timer(self._idle_seconds, lambda: self._idle_fired(made[0]))
        made.append(timer)
        self._idle_timer = timer
        timer.start()

    def _idle_fired(self, timer: Any) -> None:
        with self._control:
            if self._idle_timer is not timer:
                return  # cancelled or replaced while it was waiting for the lock
            self._idle_timer = None
            if self._active(self._current) or self._down:
                return
            reading = self._current
            if reading is not None and not reading.finished:
                return  # cancelled but its thread is still winding down
            if not self._engine_lock.acquire(blocking=False):
                return  # a synthesis or a load is in progress: the engine is not idle
            try:
                self._engine.unload()
            finally:
                self._engine_lock.release()
            release = getattr(self._player, "close", None)
            if release is not None:
                release()  # the sound device too: a running stream can keep the PC from sleeping

    # --- threads ---

    def _load(self) -> None:
        try:
            with self._engine_lock:
                self._engine.load()
        except Exception as error:
            self._on_error(error)
            return
        with self._control:
            if not self._active(self._current):
                self._arm_idle()

    def _run(self, reading: _Reading, segments: list[Segment], speed: float) -> None:
        error: Exception | None = None
        try:
            if reading.previous is not None and reading.previous.thread is not None:
                reading.previous.thread.join()
            reading.previous = None
            with self._control:
                if reading.cancel.is_set():
                    return
                self._player.resume()
            if self._voice is not None:
                self._engine.voice = self._voice
            self._play_all(reading, segments, speed)
        except Exception as caught:
            if not reading.cancel.is_set():
                error = caught
        finally:
            with self._control:
                reading.finished = True
                if self._current is reading:
                    self._arm_idle()
            if error is not None:
                self._on_error(error)

    def _play_all(self, reading: _Reading, segments: list[Segment], speed: float) -> None:
        pieces: queue.Queue = queue.Queue(maxsize=AHEAD)
        halt = threading.Event()  # the consumer is gone: the producer must not wait for room
        producer = threading.Thread(
            target=self._produce, args=(reading, halt, segments, speed, pieces), name="sloth-synthesis", daemon=True
        )
        producer.start()
        try:
            while not reading.cancel.is_set():
                try:
                    item = pieces.get(timeout=_POLL)
                except queue.Empty:
                    continue
                if item is None:
                    # The reading ended by itself: the device is given back once its last pause is heard, so the next
                    # reading opens the device the person has now. A stop, a replacement or an error never gets here.
                    self._player.drain()
                    return
                if isinstance(item, Exception):
                    raise item
                segment, samples = item
                if not self._player.play(samples):
                    return
                if not self._player.silence(self._pauses[segment.pause]):
                    return
        finally:
            halt.set()
            producer.join()

    def _produce(self, reading: _Reading, halt: threading.Event, segments: list[Segment], speed: float, pieces: queue.Queue) -> None:
        def put(item: Any) -> bool:
            while not (reading.cancel.is_set() or halt.is_set()):
                try:
                    pieces.put(item, timeout=_POLL)
                    return True
                except queue.Full:
                    continue
            return False

        try:
            for segment in segments:
                if reading.cancel.is_set() or halt.is_set():
                    return
                with self._engine_lock:
                    if reading.cancel.is_set() or halt.is_set():
                        return
                    try:
                        samples = self._engine.speak(segment.text, speed)
                    except NothingToSay:
                        # One unpronounceable segment loses itself, not the reading; its pause still sounds.
                        _log.warning("a segment of %d characters had nothing the voice could say; skipped",
                                     len(segment.text))
                        samples = _NO_SOUND
                if not put((segment, samples)):
                    return
            put(None)
        except Exception as error:
            put(error)

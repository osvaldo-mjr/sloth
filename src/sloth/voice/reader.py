"""Runs one reading at a time: synthesizes segments a few ahead of the sound, each with the voice of its own language,
cuts it at once on stop or pause, goes on from the start of the segment a pause cut, and unloads the engine after idle
time."""

from __future__ import annotations

import logging
import queue
import threading
from typing import Any, Callable, Mapping, Sequence

import numpy as np

from sloth.speech.segments import Pause, Segment
from sloth.voice.engine import NothingToSay
from sloth.voice.voices import Voice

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
        # Guarded by Reader._control:
        self.paused = False
        # The player was stopped (by the reading before this one, or by a pause) and must be told to play again before
        # this reading writes to it.
        self.must_resume = True
        self.left_paused = False  # stopped by the idle time while paused: the engine goes as soon as its thread is done


class Reader:
    def __init__(
        self,
        engine: Any,
        player: Any,
        pauses_ms: Mapping[Pause, int],
        idle_seconds: float,
        voices: Mapping[str, Voice],  # the voice of each segment language, `voices.voices_for`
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
        self._voices = dict(voices)
        self._warm: threading.Thread | None = None
        self._down = False

    @property
    def reading(self) -> bool:
        """True while a reading sounds and while it is paused: a paused reading is still the reading."""
        with self._control:
            return self._active(self._current)

    @property
    def paused(self) -> bool:
        with self._control:
            reading = self._current
            return self._active(reading) and reading.paused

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
                self._cancel(previous)
            reading = _Reading(previous)
            self._current = reading
            # The voices as they are now: one changed from the tray is used from the next reading.
            reading.thread = threading.Thread(
                target=self._run, args=(reading, list(segments), speed, dict(self._voices)), name="sloth-reading",
                daemon=True
            )
            reading.thread.start()

    def stop(self) -> None:
        with self._control:
            reading = self._current
            if reading is None or reading.finished:
                return
            self._cancel(reading)
            self._cancel_idle()  # a pause's idle time: the idle time counts from the stop
            self._arm_idle()

    def pause(self) -> None:
        """Cuts the sound and keeps the reading's place; the sound device is given back, as after a stop. Nothing when
        nothing is being read or the reading is already paused. A reading left paused for the idle time is stopped."""
        with self._control:
            reading = self._current
            if not self._active(reading) or reading.paused:
                return
            reading.paused = True
            reading.must_resume = True
            self._player.stop()
            self._cancel_idle()
            self._arm_idle()

    def go_on(self) -> None:
        """Goes on with a paused reading from the start of the segment the pause cut, or with the next segment when the
        pause fell in the silence after one. Nothing when the reading is not paused."""
        with self._control:
            reading = self._current
            if not self._active(reading) or not reading.paused:
                return
            reading.paused = False
            self._cancel_idle()

    def warm_up(self) -> None:
        with self._control:
            if self._down or (self._warm is not None and self._warm.is_alive()):
                return
            self._warm = threading.Thread(target=self._load, name="sloth-warm-up", daemon=True)
            self._warm.start()

    def set_voices(self, voices: Mapping[str, Voice]) -> None:
        """The voice of each segment language, from the next reading on."""
        with self._control:
            self._voices = dict(voices)

    def shutdown(self) -> None:
        with self._control:
            self._down = True
            self._cancel_idle()
            reading = self._current
            if reading is not None and not reading.finished:
                self._cancel(reading)
            warm = self._warm
        for thread in (reading.thread if reading else None, warm):
            if thread is not None:
                thread.join()
        with self._engine_lock:
            self._engine.unload()

    # --- call with self._control held ---

    def _cancel(self, reading: _Reading) -> None:
        reading.cancel.set()
        self._player.stop()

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

    def _unload(self) -> None:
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

    def _idle_fired(self, timer: Any) -> None:
        with self._control:
            if self._idle_timer is not timer:
                return  # cancelled or replaced while it was waiting for the lock
            self._idle_timer = None
            if self._down:
                return
            reading = self._current
            if self._active(reading):
                if reading.paused:
                    # Left paused for the idle time: stopped as a press would stop it, and the engine unloaded once
                    # the reading's thread is done with it, instead of after another idle time.
                    reading.left_paused = True
                    self._cancel(reading)
                return
            if reading is not None and not reading.finished:
                return  # cancelled but its thread is still winding down
            self._unload()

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

    def _run(self, reading: _Reading, segments: list[Segment], speed: float, voices: dict[str, Voice]) -> None:
        error: Exception | None = None
        try:
            if reading.previous is not None and reading.previous.thread is not None:
                reading.previous.thread.join()
            reading.previous = None
            if reading.cancel.is_set():
                return
            self._play_all(reading, segments, speed, voices)
        except Exception as caught:
            if not reading.cancel.is_set():
                error = caught
        finally:
            with self._control:
                reading.finished = True
                if self._current is reading:
                    if reading.left_paused and not self._down:
                        self._unload()
                    else:
                        self._arm_idle()
            if error is not None:
                self._on_error(error)

    def _play_all(self, reading: _Reading, segments: list[Segment], speed: float, voices: dict[str, Voice]) -> None:
        pieces: queue.Queue = queue.Queue(maxsize=AHEAD)
        halt = threading.Event()  # the consumer is gone: the producer must not wait for room
        producer = threading.Thread(
            target=self._produce, args=(reading, halt, segments, speed, voices, pieces), name="sloth-synthesis",
            daemon=True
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
                if not self._sound(reading, lambda: self._player.play(samples), again=True):
                    return
                if not self._sound(reading, lambda: self._player.silence(self._pauses[segment.pause]), again=False):
                    return
        finally:
            halt.set()
            producer.join()

    def _sound(self, reading: _Reading, write: Callable[[], bool], again: bool) -> bool:
        """One write, a pause waited out before it. A write a pause cuts is made again from its first sample when
        `again` (a segment), and is not when not (the silence after one: the reading goes on with the next segment).
        False once the reading is cancelled."""
        while self._may_sound(reading):
            if write() or not again:
                return True
        return False

    def _may_sound(self, reading: _Reading) -> bool:
        """Waits while the reading is paused, then lets the player sound again if it was stopped: True; False once the
        reading is cancelled.

        Only this thread tells the player to play again, and only between its own writes, so a write a pause cut has
        always returned first. A go-on that resumed the player itself could land while that write was still in flight,
        and the write would carry on from the middle of the segment."""
        while True:
            with self._control:
                if reading.cancel.is_set():
                    return False
                if not reading.paused:
                    if reading.must_resume:
                        self._player.resume()
                        reading.must_resume = False
                    return True
            reading.cancel.wait(_POLL)  # a cancel wakes it at once; a go-on within _POLL

    def _produce(self, reading: _Reading, halt: threading.Event, segments: list[Segment], speed: float,
                 voices: dict[str, Voice], pieces: queue.Queue) -> None:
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
                    voice = voices.get(segment.language) or voices["pt"]
                    try:
                        samples = self._engine.speak(segment.text, speed, voice.name, voice.language)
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

"""Runs one reading at a time: synthesizes segments a few ahead of the sound, each with the voice of its own language,
cuts it at once on stop or pause, goes on from the start of the segment a pause cut, unloads the engine after idle
time, and changes it for another when told. A reading keeps its place, without its thread, while a word is tried out
beside it and when it is left paused for the idle time: only a stop, a new reading or a change of engine ends it."""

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


class _Kept:
    """A reading with no thread: what is left of it to say, from the segment it goes on with, and the speed and voices
    it started with."""

    def __init__(self, segments: list[Segment], speed: float, voices: dict[str, Voice]) -> None:
        self.segments, self.speed, self.voices = segments, speed, voices


class _Reading:
    def __init__(self, previous: "_Reading | None", engine: Any, segments: list[Segment], speed: float,
                 voices: dict[str, Voice], trial: bool) -> None:
        self.cancel = threading.Event()
        self.finished = False
        self.previous = previous
        self.thread: threading.Thread | None = None
        self.engine = engine  # the reader's when it began: one that replaces it never speaks for this reading
        self.segments, self.speed, self.voices = segments, speed, voices
        self.trial = trial  # a word tried out beside the reading: never kept, and never ends the reading it interrupts
        # Guarded by Reader._control:
        self.place = 0  # the segment it would go on with: the one sounding, or the next once its sound is whole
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
        self._kept: _Kept | None = None  # a reading that gave its thread up and waits to go on
        self._idle_timer: Any = None
        self._voices = dict(voices)
        self._warm: threading.Thread | None = None
        self._down = False

    @property
    def reading(self) -> bool:
        """True while a reading sounds, while it is paused and while it is kept: a paused reading is still the
        reading."""
        with self._control:
            return self._active(self._current) or self._kept is not None

    @property
    def paused(self) -> bool:
        """True while there is a reading to go on with: one paused, or one kept (even while a tried word sounds)."""
        with self._control:
            reading = self._current
            return (self._active(reading) and reading.paused) or self._kept is not None

    @property
    def engine_loaded(self) -> bool:
        """False while the engine in use is not loaded or is still loading: a reading started now waits for it."""
        with self._control:
            return self._engine.loaded

    @staticmethod
    def _active(reading: _Reading | None) -> bool:
        return reading is not None and not reading.finished and not reading.cancel.is_set()

    def start(self, segments: Sequence[Segment], speed: float) -> None:
        """A new reading, in place of whatever was being read, paused or kept."""
        with self._control:
            if self._down:
                return
            self._kept = None
            # The voices as they are now: one changed from the tray is used from the next reading.
            self._begin(list(segments), speed, dict(self._voices), trial=False)

    def try_out(self, segments: Sequence[Segment], speed: float) -> None:
        """Says `segments` beside the reading, as the pronunciations window does with a word: a reading that sounds or
        is paused gives the sound up and keeps its place, and `go_on` goes on with it, during the word or after it. A
        word tried out while another one sounds replaces it."""
        with self._control:
            if self._down:
                return
            current = self._current
            if self._active(current) and not current.trial:
                self._keep(current)
            self._begin(list(segments), speed, dict(self._voices), trial=True)

    def stop(self) -> None:
        with self._control:
            self._kept = None
            reading = self._current
            if reading is None or reading.finished:
                return  # at most a kept reading, which had no thread and no sound to cut
            self._cancel(reading)
            self._cancel_idle()  # a pause's idle time: the idle time counts from the stop
            self._arm_idle()

    def pause(self) -> None:
        """Cuts the sound and keeps the reading's place; the sound device is given back, as after a stop. Nothing when
        nothing is being read or the reading is already paused. A reading left paused for the idle time keeps its
        place and gives its thread and the engine up."""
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
        pause fell in the silence after one. A kept reading goes on the same way, in place of a tried word that is
        still sounding, and synthesizes that segment again. Nothing when there is no reading to go on with."""
        with self._control:
            kept, self._kept = self._kept, None
            if kept is not None:
                if not self._down:
                    self._begin(kept.segments, kept.speed, kept.voices, trial=False)
                return
            reading = self._current
            if not self._active(reading) or not reading.paused:
                return
            reading.paused = False
            self._cancel_idle()

    def set_engine(self, engine: Any, idle_seconds: float) -> None:
        """Another engine from now on, not loaded here (`warm_up` does it), and the idle time it is kept for. A reading
        in progress is stopped, a paused or kept one is dropped, and the engine in use is unloaded before this returns.
        That waits for a segment being synthesized, but not for a load an engine can give up."""
        with self._control:
            if self._down:
                return
            self._kept = None
            self._cancel_idle()
            reading = self._current
            if reading is not None and not reading.finished:
                reading.left_paused = False  # what its end would unload is no longer the engine it used
                self._cancel(reading)
            old, self._engine = self._engine, engine
            self._idle_seconds = idle_seconds
            warm, self._warm = self._warm, None
        self._give_up(old)
        with self._engine_lock:
            old.unload()
        if warm is not None:
            warm.join()  # at its last steps, or about to find that its engine is no longer wanted

    def warm_up(self) -> None:
        with self._control:
            if self._down or (self._warm is not None and self._warm.is_alive()):
                return
            self._warm = threading.Thread(target=self._load, args=(self._engine,), name="sloth-warm-up", daemon=True)
            self._warm.start()

    def set_voices(self, voices: Mapping[str, Voice]) -> None:
        """The voice of each segment language, from the next reading on."""
        with self._control:
            self._voices = dict(voices)

    def shutdown(self) -> None:
        with self._control:
            self._down = True
            self._kept = None
            self._cancel_idle()
            reading = self._current
            if reading is not None and not reading.finished:
                self._cancel(reading)
            warm = self._warm
        self._give_up(self._engine)
        for thread in (reading.thread if reading else None, warm):
            if thread is not None:
                thread.join()
        with self._engine_lock:
            self._engine.unload()

    @staticmethod
    def _give_up(engine: Any) -> None:
        """Ends a load in progress of an engine that will not be used again, when the engine can. Without the engine
        lock, which that load holds."""
        give_up = getattr(engine, "give_up", None)
        if give_up is not None:
            give_up()

    # --- call with self._control held ---

    def _begin(self, segments: list[Segment], speed: float, voices: dict[str, Voice], trial: bool) -> None:
        """A reading of `segments` on a thread of its own, after cutting the one before it."""
        self._cancel_idle()
        previous = self._current
        if previous is not None and not previous.finished:
            self._cancel(previous)
        reading = _Reading(previous, self._engine, segments, speed, voices, trial)
        self._current = reading
        reading.thread = threading.Thread(target=self._run, args=(reading,), name="sloth-reading", daemon=True)
        reading.thread.start()

    def _keep(self, reading: _Reading) -> None:
        """Keeps what `reading` has left to say, when nothing is kept already and something is left. The caller ends
        its thread: the sound it had synthesized ahead goes with it."""
        rest = reading.segments[reading.place:]
        if self._kept is None and rest:
            self._kept = _Kept(rest, reading.speed, reading.voices)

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
                    # Left paused for the idle time: its place is kept and its thread ended, and the engine is unloaded
                    # once that thread is done with it, instead of after another idle time.
                    self._keep(reading)
                    reading.left_paused = True
                    self._cancel(reading)
                return
            if reading is not None and not reading.finished:
                return  # cancelled but its thread is still winding down
            self._unload()

    def _wanted(self, engine: Any) -> bool:
        with self._control:
            return engine is self._engine and not self._down

    def _load(self, engine: Any) -> None:
        try:
            with self._engine_lock:
                if not self._wanted(engine):
                    return  # replaced while this waited for the lock: it is unloaded and stays so
                engine.load()
        except Exception as error:
            if self._wanted(engine):  # a load given up is no failure
                self._on_error(error)
            return
        with self._control:
            if engine is self._engine and not self._active(self._current):
                self._arm_idle()

    def _run(self, reading: _Reading) -> None:
        error: Exception | None = None
        try:
            if reading.previous is not None and reading.previous.thread is not None:
                reading.previous.thread.join()
            reading.previous = None
            if reading.cancel.is_set():
                return
            self._play_all(reading)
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

    def _play_all(self, reading: _Reading) -> None:
        pieces: queue.Queue = queue.Queue(maxsize=AHEAD)
        halt = threading.Event()  # the consumer is gone: the producer must not wait for room
        producer = threading.Thread(
            target=self._produce, args=(reading, halt, reading.segments, reading.speed, reading.voices, pieces),
            name="sloth-synthesis", daemon=True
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
                with self._control:
                    reading.place += 1  # its sound is whole: a reading cut from here on goes on with the next segment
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
                        samples = reading.engine.speak(segment.text, speed, voice.name, voice.language)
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

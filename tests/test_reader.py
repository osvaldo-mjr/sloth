"""Reader against a fake engine, a fake player and a fake timer: order, stop, pause, replacement, look-ahead, idle unload,
errors, the voice of each language, and one engine changed for another."""

import logging
import sys
import threading
import time
from pathlib import Path

import numpy as np

from sloth.speech.segments import Pause, Segment
from sloth.voice.engine import GpuUnavailable, NothingToSay
from sloth.voice.reader import Reader
from sloth.voice.voices import Voice, voices_for
from sloth.voice.worker_engine import WorkerEngine

PAUSES = {Pause.CLAUSE: 120, Pause.SENTENCE: 250, Pause.LINE: 350, Pause.ITEM: 350, Pause.CELL: 200,
          Pause.PARAGRAPH: 600, Pause.HEADING: 800, Pause.END: 0}
S = Segment
VOICES = voices_for("pf_dora", "pt-br", "af_heart")


class FakeEngine:
    def __init__(self, delay=0.0, error=None, load_delay=0.0, hold=None):
        self.load_delay = load_delay
        self.hold = hold  # an Event speak waits for, to keep a synthesis in flight
        self.delay = delay
        self.error = error
        self.spoken = []
        self.voices_used = []
        self.unloads = 0
        self.loads = 0
        self.loaded = True

    def load(self):
        if self.loaded:
            return
        if self.load_delay:
            time.sleep(self.load_delay)
        self.loaded = True
        self.loads += 1

    def unload(self):
        self.loaded = False
        self.unloads += 1

    def speak(self, text, speed, voice, language):
        if self.error is not None:
            raise self.error
        self.load()
        if self.hold is not None:
            self.hold.wait(2)
        if self.delay:
            time.sleep(self.delay)
        self.spoken.append(text)
        self.voices_used.append((voice, language))
        return np.zeros(240, dtype=np.float32)


class FakePlayer:
    def __init__(self, block_first=False):
        self.calls = []
        self.stopped = False
        self.gate = threading.Event()
        if not block_first:
            self.gate.set()
        self.played = threading.Event()
        self._lock = threading.Lock()
        self.fail_next = False
        self.closes = 0
        self.drains = []

    def _do(self, call):
        if self.stopped:
            return False
        if self.fail_next:
            self.fail_next = False
            raise OSError("device lost")
        with self._lock:
            self.calls.append(call)
        self.played.set()
        self.gate.wait(2)
        return not self.stopped

    def play(self, samples):
        return self._do(("play", len(samples)))

    def silence(self, ms):
        return self._do(("silence", ms))

    def stop(self):
        self.stopped = True
        self.gate.set()

    def resume(self):
        self.stopped = False

    def close(self):
        self.closes += 1

    def drain(self):
        with self._lock:
            self.drains.append(len(self.calls))  # how much had been played when the device was given back


class FakeTimer:
    made = []

    def __init__(self, seconds, fn):
        self.seconds, self.fn, self.started, self.cancelled = seconds, fn, False, False
        FakeTimer.made.append(self)

    def start(self):
        self.started = True

    def cancel(self):
        self.cancelled = True


def wait_for(condition, timeout=2.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if condition():
            return True
        time.sleep(0.002)
    return False


def make(engine=None, player=None, errors=None):
    FakeTimer.made = []
    engine = engine or FakeEngine()
    player = player or FakePlayer()
    sink = errors if errors is not None else []
    reader = Reader(engine, player, PAUSES, 300.0, VOICES, on_error=sink.append, timer=FakeTimer)
    return reader, engine, player


def test_plays_segments_in_order_with_their_pauses():
    reader, engine, player = make()
    reader.start([S("a", Pause.SENTENCE), S("b", Pause.END)], 1.3)
    assert wait_for(lambda: len(player.calls) == 4 and not reader.reading)
    assert player.calls == [("play", 240), ("silence", 250), ("play", 240), ("silence", 0)]
    assert engine.spoken == ["a", "b"]
    assert not reader.reading
    reader.shutdown()


def test_stop_returns_at_once_and_nothing_more_is_played():
    reader, engine, player = make(FakeEngine(delay=0.05))
    reader.start([S(str(i), Pause.SENTENCE) for i in range(50)], 1.3)
    assert wait_for(lambda: player.calls)
    began = time.monotonic()
    reader.stop()
    assert time.monotonic() - began < 0.2
    assert not reader.reading
    count = len(player.calls)
    spoken = len(engine.spoken)
    time.sleep(0.3)
    assert len(player.calls) == count
    assert len(engine.spoken) <= spoken + 1  # at most the synthesis that was in flight
    reader.shutdown()


def test_start_during_a_reading_replaces_it():
    reader, engine, player = make(FakeEngine(delay=0.01))
    reader.start([S("old%d" % i, Pause.SENTENCE) for i in range(40)], 1.3)
    assert wait_for(lambda: player.calls)
    reader.start([S("new%d" % i, Pause.END) for i in range(3)], 1.3)
    assert wait_for(lambda: engine.spoken.count("new2") == 1 and not reader.reading)
    time.sleep(0.1)
    first_new = engine.spoken.index("new0")
    assert all(t.startswith("new") for t in engine.spoken[first_new:])
    assert engine.spoken[first_new:] == ["new0", "new1", "new2"]
    assert player.calls[-6:] == [("play", 240), ("silence", 0)] * 3
    reader.shutdown()


def test_long_reading_synthesizes_ahead_but_bounded():
    reader, engine, player = make(player=FakePlayer(block_first=True))
    reader.start([S("x", Pause.SENTENCE) for _ in range(2000)], 1.3)
    assert player.played.wait(2)
    time.sleep(0.3)
    assert 2 <= len(engine.spoken) <= 8
    reader.shutdown()


def test_engine_released_after_idle_and_reloaded_on_demand():
    reader, engine, player = make()
    reader.start([S("a", Pause.END)], 1.3)
    assert wait_for(lambda: not reader.reading)
    timer = FakeTimer.made[-1]
    assert timer.started and timer.seconds == 300.0
    timer.fn()
    assert engine.unloads == 1 and not engine.loaded
    reader.start([S("b", Pause.END)], 1.3)
    assert wait_for(lambda: engine.spoken == ["a", "b"] and not reader.reading)
    assert engine.loaded
    reader.shutdown()


def test_idle_timer_does_not_fire_during_a_reading():
    reader, engine, player = make(player=FakePlayer(block_first=True))
    reader.start([S("a", Pause.END)], 1.3)
    player.gate.set()
    assert wait_for(lambda: not reader.reading)
    stale = FakeTimer.made[-1]  # armed by the first reading's end
    player.gate.clear()
    player.played.clear()
    reader.start([S("b", Pause.END)], 1.3)
    assert player.played.wait(2)  # the second reading is blocked inside play
    assert reader.reading
    stale.fn()
    assert engine.unloads == 0 and player.closes == 0
    player.gate.set()
    assert wait_for(lambda: not reader.reading)
    reader.shutdown()


def test_idle_timer_does_not_fire_while_a_stopped_reading_winds_down():
    hold = threading.Event()
    reader, engine, player = make(FakeEngine(hold=hold))
    reader.start([S("a", Pause.END)], 1.3)
    assert wait_for(lambda: engine.loaded and not hold.is_set() and reader._engine_lock.locked())
    reader.stop()  # arms the timer; the thread is still inside the synthesis
    timer = FakeTimer.made[-1]
    timer.fn()
    assert engine.unloads == 0 and player.closes == 0
    hold.set()
    reader.shutdown()


def test_a_stale_timer_does_not_clear_or_replace_its_successor():
    reader, engine, player = make()
    reader.start([S("a", Pause.END)], 1.3)
    assert wait_for(lambda: not reader.reading)
    first = FakeTimer.made[-1]
    reader.start([S("b", Pause.END)], 1.3)  # cancels the first
    assert wait_for(lambda: engine.spoken == ["a", "b"] and not reader.reading)
    second = FakeTimer.made[-1]
    assert second is not first
    first.fn()  # it had already fired and was waiting for the lock
    assert engine.unloads == 0
    second.fn()
    assert engine.unloads == 1
    reader.shutdown()


def test_the_sound_device_is_released_when_the_engine_is():
    reader, engine, player = make()
    reader.start([S("a", Pause.END)], 1.3)
    assert wait_for(lambda: not reader.reading)
    assert player.closes == 0
    FakeTimer.made[-1].fn()
    assert engine.unloads == 1 and player.closes == 1
    reader.shutdown()


def test_a_reading_that_ends_by_itself_gives_the_sound_device_back_after_its_last_pause():
    # So the next reading opens the device the person has now, not the one open five minutes ago.
    reader, engine, player = make()
    reader.start([S("a", Pause.SENTENCE), S("b", Pause.END)], 1.3)
    assert wait_for(lambda: not reader.reading)
    assert player.drains == [4] and player.closes == 0
    reader.shutdown()


def test_a_stopped_reading_does_not_drain():
    reader, engine, player = make(FakeEngine(delay=0.05))
    reader.start([S(str(i), Pause.SENTENCE) for i in range(50)], 1.3)
    assert wait_for(lambda: player.calls)
    reader.stop()
    reader.shutdown()
    assert player.drains == []


def test_a_replaced_reading_does_not_drain_and_its_successor_does():
    reader, engine, player = make(FakeEngine(delay=0.01))
    reader.start([S("old%d" % i, Pause.SENTENCE) for i in range(40)], 1.3)
    assert wait_for(lambda: player.calls)
    reader.start([S("new", Pause.END)], 1.3)
    assert wait_for(lambda: engine.spoken.count("new") == 1 and not reader.reading)
    assert len(player.drains) == 1 and player.drains[0] == len(player.calls)
    reader.shutdown()


def test_a_failed_reading_does_not_drain():
    errors = []
    reader, engine, player = make(FakeEngine(error=GpuUnavailable("no card")), errors=errors)
    reader.start([S("a", Pause.END)], 1.3)
    assert wait_for(lambda: errors and not reader.reading)
    assert player.drains == []
    reader.shutdown()


def test_the_default_timer_is_a_daemon():
    from sloth.voice.reader import _daemon_timer

    timer = _daemon_timer(1.0, lambda: None)
    assert timer.daemon is True


def test_a_start_during_the_warm_up_waits_for_it_and_the_engine_loads_once():
    engine = FakeEngine(load_delay=0.2)
    engine.loaded = False
    reader, engine, player = make(engine)
    reader.warm_up()
    assert wait_for(lambda: reader._engine_lock.locked())  # the load is under way
    reader.start([S("a", Pause.END)], 1.3)
    assert wait_for(lambda: engine.spoken == ["a"] and not reader.reading)
    assert engine.loads == 1
    assert player.calls == [("play", 240), ("silence", 0)]
    reader.shutdown()


def test_a_device_error_ends_the_reading_and_a_later_start_plays():
    errors = []
    reader, engine, player = make(errors=errors)
    player.fail_next = True
    reader.start([S("a", Pause.END)], 1.3)
    assert wait_for(lambda: errors and not reader.reading)
    assert isinstance(errors[0], OSError)
    reader.start([S("b", Pause.END)], 1.3)
    assert wait_for(lambda: player.calls == [("play", 240), ("silence", 0)] and not reader.reading)
    reader.shutdown()


def test_error_ends_the_reading_and_reaches_on_error():
    errors = []
    engine = FakeEngine(error=GpuUnavailable("no card"))
    reader, engine, player = make(engine, errors=errors)
    reader.start([S("a", Pause.END)], 1.3)
    assert wait_for(lambda: errors)
    assert isinstance(errors[0], GpuUnavailable)
    assert wait_for(lambda: not reader.reading)
    engine.error = None
    reader.start([S("b", Pause.END)], 1.3)
    assert wait_for(lambda: engine.spoken == ["b"] and not reader.reading)
    assert len(errors) == 1
    reader.shutdown()


def test_a_segment_the_voice_cannot_pronounce_is_skipped_and_logged_without_its_text(caplog):
    secret = "seg" + "redo"
    errors = []
    engine = FakeEngine()
    speak = engine.speak

    def refusing(text, *rest):
        if text == secret:
            raise NothingToSay("a segment of 7 characters produced no phonemes")
        return speak(text, *rest)

    engine.speak = refusing
    reader, engine, player = make(engine, errors=errors)
    with caplog.at_level(logging.WARNING, logger="sloth.voice.reader"):
        reader.start([S("a", Pause.SENTENCE), S(secret, Pause.PARAGRAPH), S("b", Pause.END)], 1.3)
        assert wait_for(lambda: not reader.reading)
    assert engine.spoken == ["a", "b"] and errors == []
    # its pause still sounds, so what follows does not run into what came before
    assert player.calls == [("play", 240), ("silence", 250), ("play", 0), ("silence", 600), ("play", 240), ("silence", 0)]
    assert "skipped" in caplog.text and secret not in caplog.text
    reader.shutdown()


def test_each_segment_is_spoken_with_the_voice_and_phonemizer_language_of_its_own_language_in_order():
    reader, engine, player = make()
    reader.start([S("a", Pause.SENTENCE), S("b", Pause.PARAGRAPH, "en"), S("c", Pause.SENTENCE, "en"),
                  S("d", Pause.END)], 1.3)
    assert wait_for(lambda: not reader.reading)
    assert engine.spoken == ["a", "b", "c", "d"]
    assert engine.voices_used == [("pf_dora", "pt-br"), ("af_heart", "en-us"), ("af_heart", "en-us"),
                                  ("pf_dora", "pt-br")]
    reader.shutdown()


def test_a_british_voice_is_read_as_british_english():
    reader, engine, player = make()
    reader.set_voices(voices_for("pf_dora", "pt-br", "bf_emma"))
    reader.start([S("a", Pause.END, "en")], 1.3)
    assert wait_for(lambda: not reader.reading)
    assert engine.voices_used == [("bf_emma", "en-gb")]
    reader.shutdown()


def test_voices_changed_during_a_reading_hold_from_the_next_reading():
    reader, engine, player = make(player=FakePlayer(block_first=True))
    reader.start([S("a", Pause.END), S("b", Pause.END, "en")], 1.3)
    assert player.played.wait(2)
    reader.set_voices({"pt": Voice("pm_alex", "pt-br"), "en": Voice("bm_george", "en-gb")})
    player.gate.set()
    assert wait_for(lambda: not reader.reading)
    assert engine.voices_used == [("pf_dora", "pt-br"), ("af_heart", "en-us")]
    reader.start([S("c", Pause.END), S("d", Pause.END, "en")], 1.3)
    assert wait_for(lambda: len(engine.voices_used) == 4 and not reader.reading)
    assert engine.voices_used[2:] == [("pm_alex", "pt-br"), ("bm_george", "en-gb")]
    reader.shutdown()


def test_stop_on_an_idle_reader_is_a_no_op():
    reader, engine, player = make()
    reader.stop()
    assert not FakeTimer.made and player.stopped is False
    reader.shutdown()


def test_warm_up_loads_in_the_background_and_reports_failure():
    errors = []
    engine = FakeEngine()
    engine.loaded = False
    reader, engine, player = make(engine, errors=errors)
    reader.warm_up()
    assert wait_for(lambda: engine.loads == 1)
    bad = FakeEngine()
    bad.load = lambda: (_ for _ in ()).throw(GpuUnavailable("x"))
    reader2, *_ = make(bad, errors=errors)
    reader2.warm_up()
    assert wait_for(lambda: errors)
    reader.shutdown()
    reader2.shutdown()


def test_shutdown_leaves_no_thread_alive():
    before = {t for t in threading.enumerate()}
    reader, engine, player = make(FakeEngine(delay=0.02))
    reader.start([S("x", Pause.SENTENCE) for _ in range(100)], 1.3)
    assert wait_for(lambda: player.calls)
    reader.warm_up()
    reader.shutdown()
    assert {t for t in threading.enumerate() if t.name.startswith("sloth-")} <= before
    assert engine.unloads >= 1


# Pause: a stretch of tests driven by a player whose every write is held until the test lets it through.

class SizedEngine(FakeEngine):
    """Ten samples per character, so each segment's sound can be told apart in the player's log."""

    def speak(self, text, *rest):
        super().speak(text, *rest)
        return np.zeros(10 * len(text), dtype=np.float32)


class HeldPlayer:
    """Every write is held until `release` lets it finish or `stop` cuts it, as the real player's abort cuts a write in
    flight; a write asked for while stopped is refused at once. `log` holds every call in order, with the test's own
    marks among them, so what sounded before and after a mark is read from one list."""

    def __init__(self):
        self.log = []
        self.writing = None  # the write in flight
        self.fail_next = False
        self.free = False  # every write passes without waiting
        self._stopped = False
        self._releases = 0
        self._changed = threading.Condition()

    def _write(self, call):
        with self._changed:
            if self.fail_next:
                self.fail_next = False
                raise OSError("device lost")
            if self._stopped:
                self.log.append(("refused",) + call)
                return False
            self.log.append(call)
            self.writing = call
            self._changed.notify_all()
            while not (self._stopped or self.free or self._releases):
                self._changed.wait()
            self.writing = None
            self._changed.notify_all()
            if self._stopped:
                return False
            if not self.free:
                self._releases -= 1
            return True

    def play(self, samples):
        return self._write(("play", len(samples)))

    def silence(self, ms):
        return self._write(("silence", ms))

    def stop(self):
        with self._changed:
            self._stopped = True
            self.log.append("stop")
            self._changed.notify_all()

    def resume(self):
        with self._changed:
            self._stopped = False
            self.log.append("resume")

    def close(self):
        with self._changed:
            self.log.append("close")

    def drain(self):
        with self._changed:
            self.log.append("drain")

    def mark(self, note):
        with self._changed:
            self.log.append(note)

    def release(self):
        with self._changed:
            self._releases += 1
            self._changed.notify_all()

    def let_everything_through(self):
        with self._changed:
            self.free = True
            self._changed.notify_all()

    def wait_writing(self, call):
        with self._changed:
            return self._changed.wait_for(lambda: self.writing == call, 2)

    def wait_idle(self):
        """Until no write is in flight: a cut write has returned to the reader."""
        with self._changed:
            return self._changed.wait_for(lambda: self.writing is None, 2)


def held(errors=None, engine=None):
    return make(engine or SizedEngine(), HeldPlayer(), errors)


TWO = [S("a", Pause.SENTENCE), S("bb", Pause.END)]  # sounds of 10 and 20 samples


def test_a_pause_cuts_the_sound_and_going_on_says_the_cut_segment_again_from_its_first_sample():
    reader, engine, player = held()
    reader.start(TWO, 1.3)
    assert player.wait_writing(("play", 10))
    reader.pause()
    assert player.wait_idle()
    assert reader.reading and reader.paused  # a paused reading is still the reading
    player.mark("go on")
    reader.go_on()
    assert player.wait_writing(("play", 10))
    assert not reader.paused
    player.let_everything_through()
    assert wait_for(lambda: not reader.reading)
    assert player.log == ["resume", ("play", 10), "stop", "go on",
                          "resume", ("play", 10), ("silence", 250), ("play", 20), ("silence", 0), "drain"]
    assert engine.spoken == ["a", "bb"]  # said again from the samples it had, not synthesized again
    reader.shutdown()


def test_a_pause_in_the_silence_after_a_segment_goes_on_with_the_next_segment():
    reader, engine, player = held()
    reader.start(TWO, 1.3)
    assert player.wait_writing(("play", 10))
    player.release()
    assert player.wait_writing(("silence", 250))
    reader.pause()
    assert player.wait_idle()
    player.mark("go on")
    reader.go_on()
    assert player.wait_writing(("play", 20))
    player.let_everything_through()
    assert wait_for(lambda: not reader.reading)
    assert player.log == ["resume", ("play", 10), ("silence", 250), "stop", "go on",
                          "resume", ("play", 20), ("silence", 0), "drain"]
    reader.shutdown()


def test_a_pause_before_the_first_sound_holds_the_reading_until_it_goes_on():
    hold = threading.Event()
    reader, engine, player = held(engine=SizedEngine(hold=hold))
    reader.start(TWO, 1.3)
    assert wait_for(lambda: reader._engine_lock.locked())  # the first segment is being synthesized
    reader.pause()
    hold.set()
    assert wait_for(lambda: engine.spoken == ["a", "bb"])
    assert reader.reading and reader.paused
    player.mark("go on")
    reader.go_on()
    player.let_everything_through()
    assert wait_for(lambda: not reader.reading)
    assert player.log == ["stop", "go on", "resume", ("play", 10), ("silence", 250), ("play", 20), ("silence", 0),
                          "drain"]
    reader.shutdown()


def test_a_pause_and_a_go_on_before_the_cut_write_returns_still_say_the_segment_again():
    # The player is told to play again by the reading's own thread once its cut write is back, never by the press: a
    # resume landing while the write is still in flight would let it go on sounding from the middle of the segment.
    reader, engine, player = held()
    reader.start(TWO, 1.3)
    assert player.wait_writing(("play", 10))
    with player._changed:  # the write cannot return while the test holds the player
        reader.pause()
        reader.go_on()
    player.let_everything_through()
    assert wait_for(lambda: not reader.reading)
    assert player.log == ["resume", ("play", 10), "stop",
                          "resume", ("play", 10), ("silence", 250), ("play", 20), ("silence", 0), "drain"]
    reader.shutdown()


def test_pausing_twice_or_going_on_while_sounding_changes_nothing():
    reader, engine, player = held()
    reader.go_on()  # nothing to go on with
    reader.start(TWO, 1.3)
    assert player.wait_writing(("play", 10))
    reader.go_on()
    assert not reader.paused and player.log == ["resume", ("play", 10)]
    reader.pause()
    reader.pause()
    assert reader.paused and player.log == ["resume", ("play", 10), "stop"]
    reader.go_on()
    player.let_everything_through()
    assert wait_for(lambda: not reader.reading)
    assert player.log.count(("play", 10)) == 2
    reader.shutdown()


def test_a_pause_with_nothing_being_read_does_nothing():
    reader, engine, player = held()
    reader.pause()
    assert not reader.paused and player.log == [] and not FakeTimer.made
    reader.start([S("a", Pause.END)], 1.3)
    player.let_everything_through()
    assert wait_for(lambda: not reader.reading)
    made = len(FakeTimer.made)
    reader.pause()  # the reading has ended
    assert not reader.paused and player.log[-1] == "drain" and len(FakeTimer.made) == made
    reader.shutdown()


def test_a_stop_while_paused_ends_the_reading_for_good():
    reader, engine, player = held()
    reader.start(TWO, 1.3)
    assert player.wait_writing(("play", 10))
    reader.pause()
    assert player.wait_idle()
    reader.stop()
    assert not reader.reading and not reader.paused
    assert wait_for(lambda: reader._current.finished)
    reader.go_on()  # the stopped reading does not come back
    assert player.log == ["resume", ("play", 10), "stop", "stop"]  # no drain: a stopped reading does not drain
    assert FakeTimer.made[-1].started and FakeTimer.made[-1].seconds == 300.0
    reader.shutdown()


def test_a_new_reading_replaces_a_paused_one():
    reader, engine, player = held()
    reader.start(TWO, 1.3)
    assert player.wait_writing(("play", 10))
    reader.pause()
    assert player.wait_idle()
    reader.start([S("ccc", Pause.END)], 1.3)
    assert not reader.paused  # the new reading is not paused
    player.let_everything_through()
    assert wait_for(lambda: not reader.reading)
    assert player.log == ["resume", ("play", 10), "stop", "stop", "resume", ("play", 30), ("silence", 0), "drain"]
    reader.shutdown()


def test_an_engine_error_while_paused_ends_the_reading_as_it_would_while_sounding():
    errors = []
    engine = SizedEngine()
    speak = engine.speak

    def failing_on_the_second(text, *rest):
        if text == "bb":
            raise GpuUnavailable("no card")
        return speak(text, *rest)

    engine.speak = failing_on_the_second
    reader, engine, player = held(errors, engine)
    reader.start(TWO, 1.3)
    assert player.wait_writing(("play", 10))
    reader.pause()
    assert player.wait_idle()
    player.mark("go on")
    reader.go_on()
    player.let_everything_through()
    assert wait_for(lambda: errors and not reader.reading)
    # What was synthesized before the failure is still said, in order, then the error ends the reading.
    assert player.log == ["resume", ("play", 10), "stop", "go on", "resume", ("play", 10), ("silence", 250)]
    assert len(errors) == 1 and isinstance(errors[0], GpuUnavailable)
    reader.shutdown()


def test_a_device_that_fails_when_the_reading_goes_on_ends_it_with_the_error():
    errors = []
    reader, engine, player = held(errors)
    reader.start(TWO, 1.3)
    assert player.wait_writing(("play", 10))
    reader.pause()
    assert player.wait_idle()
    player.fail_next = True
    reader.go_on()
    assert wait_for(lambda: errors and not reader.reading)
    assert isinstance(errors[0], OSError)
    reader.shutdown()


def test_shutdown_while_paused_returns_and_leaves_no_thread_alive():
    before = {t for t in threading.enumerate()}
    reader, engine, player = held()
    reader.start([S(str(i), Pause.SENTENCE) for i in range(100)], 1.3)
    assert player.wait_writing(("play", 10))
    reader.pause()
    assert player.wait_idle()
    quitting = threading.Thread(target=reader.shutdown)
    quitting.start()
    quitting.join(2)
    assert not quitting.is_alive()
    assert {t for t in threading.enumerate() if t.name.startswith("sloth-")} <= before
    assert engine.unloads == 1


def test_a_reading_left_paused_for_the_idle_time_keeps_its_place_and_the_engine_is_unloaded():
    before = {t for t in threading.enumerate()}
    reader, engine, player = held()
    reader.start(TWO, 1.3)
    assert player.wait_writing(("play", 10))
    player.release()
    assert player.wait_writing(("silence", 250))
    player.release()
    assert player.wait_writing(("play", 20))
    reader.pause()
    timer = FakeTimer.made[-1]
    assert timer.started and timer.seconds == 300.0
    assert player.wait_idle()
    timer.fn()
    assert reader.reading and reader.paused  # still the reading, still paused: only its thread and the engine went
    assert wait_for(lambda: engine.unloads == 1 and player.log[-1] == "close")
    assert wait_for(lambda: {t for t in threading.enumerate() if t.name.startswith("sloth-")} <= before)
    player.mark("go on")
    reader.go_on()  # the engine loads again and the reading goes on from the segment the pause cut
    assert not reader.paused
    player.let_everything_through()
    assert wait_for(lambda: not reader.reading)
    assert player.log[player.log.index("go on"):] == ["go on", "resume", ("play", 20), ("silence", 0), "drain"]
    assert engine.spoken == ["a", "bb", "bb"] and engine.loads == 1
    reader.shutdown()


def test_a_reading_left_paused_after_its_last_segment_has_no_place_to_keep():
    reader, engine, player = held()
    reader.start([S("a", Pause.END)], 1.3)
    assert player.wait_writing(("play", 10))
    player.release()
    assert player.wait_writing(("silence", 0))
    reader.pause()
    assert player.wait_idle()
    FakeTimer.made[-1].fn()
    assert not reader.reading and not reader.paused
    reader.go_on()  # nothing to go on with
    assert wait_for(lambda: engine.unloads == 1)
    assert engine.spoken == ["a"]
    reader.shutdown()


# A word tried out: what the pronunciations window says, beside the reading.

WORD = [S("ccc", Pause.END)]  # a sound of 30 samples


def test_a_word_tried_out_while_paused_is_said_and_the_reading_goes_on_from_where_it_was_paused():
    reader, engine, player = held()
    reader.start(TWO, 1.3)
    assert player.wait_writing(("play", 10))
    reader.pause()
    assert player.wait_idle()
    reader.try_out(WORD, 1.3)
    assert reader.reading and reader.paused  # the reading is still there, paused, while the word sounds
    assert player.wait_writing(("play", 30))
    player.release()
    assert player.wait_writing(("silence", 0))
    player.release()
    assert wait_for(lambda: player.log[-1] == "drain")
    assert reader.reading and reader.paused  # and after the word has been said
    player.mark("go on")
    reader.go_on()
    assert player.wait_writing(("play", 10))
    assert not reader.paused
    player.let_everything_through()
    assert wait_for(lambda: not reader.reading)
    assert player.log == ["resume", ("play", 10), "stop", "stop", "resume", ("play", 30), ("silence", 0), "drain",
                          "go on", "resume", ("play", 10), ("silence", 250), ("play", 20), ("silence", 0), "drain"]
    reader.shutdown()


def test_a_word_tried_out_while_the_reading_sounds_leaves_it_paused_at_the_segment_that_was_sounding():
    reader, engine, player = held()
    reader.start(TWO, 1.3)
    assert player.wait_writing(("play", 10))
    player.release()
    assert player.wait_writing(("silence", 250))
    player.release()
    assert player.wait_writing(("play", 20))
    reader.try_out(WORD, 1.3)
    assert reader.paused
    assert player.wait_writing(("play", 30))
    player.let_everything_through()
    assert wait_for(lambda: player.log[-1] == "drain")
    player.mark("go on")
    reader.go_on()
    assert wait_for(lambda: not reader.reading)
    assert player.log[player.log.index("go on"):] == ["go on", "resume", ("play", 20), ("silence", 0), "drain"]
    reader.shutdown()


def test_going_on_while_the_tried_word_sounds_cuts_it_and_goes_on_with_the_reading():
    reader, engine, player = held()
    reader.start(TWO, 1.3)
    assert player.wait_writing(("play", 10))
    reader.pause()
    assert player.wait_idle()
    reader.try_out(WORD, 1.3)
    assert player.wait_writing(("play", 30))
    reader.go_on()
    assert player.wait_writing(("play", 10))
    player.let_everything_through()
    assert wait_for(lambda: not reader.reading)
    # The third stop is the going on, cutting the word: its own silence and drain never come.
    assert player.log == ["resume", ("play", 10), "stop", "stop", "resume", ("play", 30), "stop",
                          "resume", ("play", 10), ("silence", 250), ("play", 20), ("silence", 0), "drain"]
    reader.shutdown()


def test_a_second_word_tried_out_replaces_the_first_and_the_reading_is_still_kept():
    reader, engine, player = held()
    reader.start(TWO, 1.3)
    assert player.wait_writing(("play", 10))
    reader.pause()
    assert player.wait_idle()
    reader.try_out(WORD, 1.3)
    assert player.wait_writing(("play", 30))
    reader.try_out([S("dddd", Pause.END)], 1.3)
    assert player.wait_writing(("play", 40))
    player.let_everything_through()
    assert wait_for(lambda: player.log[-1] == "drain")
    assert reader.paused
    reader.go_on()
    assert wait_for(lambda: not reader.reading)
    assert player.log[-5:] == [("play", 10), ("silence", 250), ("play", 20), ("silence", 0), "drain"]
    reader.shutdown()


def test_a_word_tried_out_with_nothing_being_read_is_just_said():
    reader, engine, player = held()
    reader.try_out(WORD, 1.3)
    assert reader.reading and not reader.paused
    player.let_everything_through()
    assert wait_for(lambda: not reader.reading)
    assert player.log == ["resume", ("play", 30), ("silence", 0), "drain"]
    reader.go_on()  # nothing was kept
    assert not reader.reading
    reader.shutdown()


def test_a_stop_ends_a_kept_reading_for_good_and_cuts_the_word():
    reader, engine, player = held()
    reader.start(TWO, 1.3)
    assert player.wait_writing(("play", 10))
    reader.pause()
    assert player.wait_idle()
    reader.try_out(WORD, 1.3)
    assert player.wait_writing(("play", 30))
    reader.stop()
    assert not reader.reading and not reader.paused
    reader.go_on()  # the stopped reading does not come back
    assert wait_for(lambda: reader._current.finished)
    assert ("play", 10) not in player.log[2:]
    reader.shutdown()


def test_a_stop_after_the_word_was_said_ends_the_kept_reading():
    reader, engine, player = held()
    reader.start(TWO, 1.3)
    assert player.wait_writing(("play", 10))
    reader.pause()
    assert player.wait_idle()
    reader.try_out(WORD, 1.3)
    player.let_everything_through()
    assert wait_for(lambda: player.log[-1] == "drain")
    assert reader.reading
    reader.stop()
    assert not reader.reading and not reader.paused
    reader.shutdown()


def test_a_new_reading_replaces_a_kept_one():
    reader, engine, player = held()
    reader.start(TWO, 1.3)
    assert player.wait_writing(("play", 10))
    reader.pause()
    assert player.wait_idle()
    reader.try_out(WORD, 1.3)
    reader.start([S("eeeee", Pause.END)], 1.3)
    assert not reader.paused
    player.let_everything_through()
    assert wait_for(lambda: not reader.reading)
    assert player.log[-3:] == [("play", 50), ("silence", 0), "drain"]
    reader.go_on()
    assert not reader.reading
    reader.shutdown()


def test_the_kept_reading_goes_on_with_the_voices_and_speed_it_started_with():
    reader, engine, player = held()
    reader.start([S("a", Pause.SENTENCE, "en")], 1.1)
    assert player.wait_writing(("play", 10))
    reader.try_out(WORD, 1.3)
    reader.set_voices(voices_for("pf_dora", "pt-br", "bf_emma"))
    player.let_everything_through()
    assert wait_for(lambda: player.log[-1] == "drain")
    reader.go_on()
    assert wait_for(lambda: not reader.reading)
    assert engine.voices_used == [("af_heart", "en-us"), ("pf_dora", "pt-br"), ("af_heart", "en-us")]
    reader.shutdown()


def test_shutdown_with_a_kept_reading_leaves_no_thread_alive():
    before = {t for t in threading.enumerate()}
    reader, engine, player = held()
    reader.start(TWO, 1.3)
    assert player.wait_writing(("play", 10))
    reader.try_out(WORD, 1.3)
    assert player.wait_writing(("play", 30))
    reader.shutdown()
    assert not reader.reading and not reader.paused
    assert {t for t in threading.enumerate() if t.name.startswith("sloth-")} <= before
    reader.go_on()  # a reader that is down starts nothing
    assert {t for t in threading.enumerate() if t.name.startswith("sloth-")} <= before


def test_going_on_cancels_the_idle_time_of_the_pause():
    reader, engine, player = held()
    reader.start(TWO, 1.3)
    assert player.wait_writing(("play", 10))
    reader.pause()
    first = FakeTimer.made[-1]
    reader.go_on()
    assert first.cancelled
    assert player.wait_writing(("play", 10))
    first.fn()  # it had already fired and was waiting for the lock
    assert reader.reading and engine.unloads == 0
    reader.pause()
    second = FakeTimer.made[-1]
    assert second is not first and second.started  # a second pause counts its own idle time
    reader.go_on()
    player.let_everything_through()
    assert wait_for(lambda: not reader.reading)
    reader.shutdown()


# One engine changed for another.

class GivenUpEngine(FakeEngine):
    """Loads until it is given up, as a worker that takes a minute to be ready does."""

    def __init__(self):
        super().__init__()
        self.loaded = False
        self.loading, self.given_up = threading.Event(), threading.Event()

    def load(self):
        self.loading.set()
        if self.given_up.wait(20):
            raise RuntimeError("given up")
        super().load()

    def give_up(self):
        self.given_up.set()


def timed(action):
    began = time.monotonic()
    action()
    return time.monotonic() - began


def unloaded():
    engine = FakeEngine()
    engine.loaded = False
    return engine


def test_another_engine_reads_from_then_on_with_its_own_idle_time_and_the_old_one_is_unloaded():
    reader, engine, player = make()
    other = unloaded()
    reader.start([S("a", Pause.END)], 1.3)
    assert wait_for(lambda: not reader.reading)
    armed = FakeTimer.made[-1]
    reader.set_engine(other, 1800.0)
    assert engine.unloads == 1 and other.unloads == 0 and armed.cancelled
    reader.warm_up()
    assert wait_for(lambda: other.loads == 1 and FakeTimer.made[-1] is not armed)
    assert FakeTimer.made[-1].seconds == 1800.0
    armed.fn()  # it had already fired and was waiting for the lock
    assert other.unloads == 0
    reader.start([S("b", Pause.END)], 1.3)
    assert wait_for(lambda: not reader.reading)
    assert engine.spoken == ["a"] and other.spoken == ["b"]
    reader.shutdown()
    assert other.unloads == 1 and engine.unloads == 1


def test_a_change_of_engine_stops_a_reading_in_progress_and_the_old_engine_is_not_loaded_again():
    errors = []
    reader, engine, player = make(FakeEngine(delay=0.05), errors=errors)
    reader.start([S(str(i), Pause.SENTENCE) for i in range(50)], 1.3)
    assert wait_for(lambda: player.calls)
    reader.set_engine(unloaded(), 1800.0)
    assert not reader.reading
    count, spoken = len(player.calls), len(engine.spoken)
    time.sleep(0.2)
    assert len(player.calls) == count and len(engine.spoken) == spoken
    assert engine.unloads == 1 and not engine.loaded and errors == []
    reader.shutdown()


def test_a_change_of_engine_drops_a_paused_reading_and_a_kept_one():
    for kept in (False, True):
        reader, engine, player = held()
        reader.start(TWO, 1.3)
        assert player.wait_writing(("play", 10))
        reader.pause()
        assert player.wait_idle()
        if kept:
            reader.try_out(WORD, 1.3)
        reader.set_engine(unloaded(), 1800.0)
        assert not reader.reading and not reader.paused
        reader.go_on()
        assert not reader.reading
        reader.shutdown()


def test_a_reading_left_paused_does_not_take_the_new_engine_with_it():
    hold = threading.Event()
    reader, engine, player = held(engine=SizedEngine(hold=hold))
    reader.start(TWO, 1.3)
    assert wait_for(lambda: reader._engine_lock.locked())
    reader.pause()
    FakeTimer.made[-1].fn()  # left paused: its thread is winding down, and would unload the engine at its end
    other = FakeEngine()
    changing = threading.Thread(target=reader.set_engine, args=(other, 1800.0))
    changing.start()
    assert wait_for(lambda: reader._engine is other)
    hold.set()
    changing.join(5)
    assert wait_for(lambda: reader._current.finished)
    assert engine.unloads == 1 and other.unloads == 0
    reader.shutdown()


def test_a_change_of_engine_does_not_wait_for_a_warm_up_and_the_new_engine_warms_up_in_silence():
    errors, engine = [], GivenUpEngine()
    reader, *_ = make(engine, errors=errors)
    reader.warm_up()
    assert engine.loading.wait(2)
    other = unloaded()
    assert timed(lambda: reader.set_engine(other, 300.0)) < 2
    reader.warm_up()  # not refused because of the old engine's
    assert wait_for(lambda: other.loads == 1)
    reader.shutdown()
    assert errors == []


def test_a_change_of_engine_does_not_wait_for_a_reading_that_is_loading_it():
    errors, engine = [], GivenUpEngine()
    reader, *_ = make(engine, errors=errors)
    reader.start(TWO, 1.3)
    assert engine.loading.wait(2)
    assert timed(lambda: reader.set_engine(unloaded(), 300.0)) < 2
    reader.shutdown()
    assert errors == [] and engine.spoken == []


def test_quitting_does_not_wait_for_a_load_and_says_nothing():
    for begin in (lambda reader: reader.warm_up(), lambda reader: reader.start(TWO, 1.3)):
        errors, engine = [], GivenUpEngine()
        reader, *_ = make(engine, errors=errors)
        begin(reader)
        assert engine.loading.wait(2)
        assert timed(reader.shutdown) < 2
        assert errors == [] and engine.unloads == 1


def test_a_warm_up_that_had_not_begun_to_load_leaves_the_replaced_engine_unloaded():
    engine = unloaded()
    reader, *_ = make(engine)
    with reader._engine_lock:  # held as by a reading, so the warm-up waits
        reader.warm_up()
        changing = threading.Thread(target=reader.set_engine, args=(FakeEngine(), 300.0))
        changing.start()
        assert wait_for(lambda: reader._engine is not engine)
    changing.join(5)
    assert not changing.is_alive() and engine.loads == 0 and not engine.loaded
    reader.shutdown()


def test_the_reader_says_whether_the_engine_in_use_is_loaded():
    reader, engine, player = make()
    assert reader.engine_loaded
    reader.set_engine(unloaded(), 300.0)
    assert not reader.engine_loaded
    reader.shutdown()


def test_a_reader_that_is_down_takes_no_other_engine():
    reader, engine, player = make()
    reader.shutdown()
    other = FakeEngine()
    reader.set_engine(other, 300.0)
    reader.warm_up()
    assert reader._engine is engine and other.unloads == 0


def test_a_real_worker_that_is_slow_to_be_ready_holds_up_neither_a_change_of_engine_nor_quitting(tmp_path):
    command = [sys.executable, str(Path(__file__).with_name("fake_voice_worker.py"))]
    for number, end in enumerate([lambda reader: reader.set_engine(unloaded(), 300.0), Reader.shutdown]):
        record, errors = tmp_path / f"record{number}.txt", []
        engine = WorkerEngine([*command, str(record), "slow"], tmp_path / "worker.log")
        reader, *_ = make(engine, errors=errors)
        reader.warm_up()
        reader.start(TWO, 1.3)  # and a reading waiting for the same load
        assert wait_for(lambda: record.exists(), 10)
        assert timed(lambda: end(reader)) < 5  # the fake would have taken 30 s
        reader.shutdown()
        assert errors == [] and not engine.loaded
        assert record.read_text(encoding="utf-8").split() == ["start"]  # and no second worker was started

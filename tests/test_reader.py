"""Reader against a fake engine, a fake player and a fake timer: order, stop, replacement, look-ahead, idle unload, errors, voice."""

import logging
import threading
import time

import numpy as np

from sloth.speech.segments import Pause, Segment
from sloth.voice.engine import GpuUnavailable, NothingToSay
from sloth.voice.reader import Reader

PAUSES = {Pause.CLAUSE: 120, Pause.SENTENCE: 250, Pause.LINE: 350, Pause.ITEM: 350, Pause.CELL: 200,
          Pause.PARAGRAPH: 600, Pause.HEADING: 800, Pause.END: 0}
S = Segment


class FakeEngine:
    def __init__(self, delay=0.0, error=None, load_delay=0.0, hold=None):
        self.voice = "pf_dora"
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

    def speak(self, text, speed):
        if self.error is not None:
            raise self.error
        self.load()
        if self.hold is not None:
            self.hold.wait(2)
        if self.delay:
            time.sleep(self.delay)
        self.spoken.append(text)
        self.voices_used.append(self.voice)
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
    reader = Reader(engine, player, PAUSES, 300.0, on_error=sink.append, timer=FakeTimer)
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

    def refusing(text, speed):
        if text == secret:
            raise NothingToSay("a segment of 7 characters produced no phonemes")
        return speak(text, speed)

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


def test_set_voice_holds_from_the_next_reading():
    reader, engine, player = make(player=FakePlayer(block_first=True))
    reader.start([S("a", Pause.END), S("b", Pause.END)], 1.3)
    assert player.played.wait(2)
    reader.set_voice("pm_alex")
    player.gate.set()
    assert wait_for(lambda: not reader.reading)
    assert engine.voices_used == ["pf_dora", "pf_dora"]
    reader.start([S("c", Pause.END)], 1.3)
    assert wait_for(lambda: len(engine.voices_used) == 3 and not reader.reading)
    assert engine.voices_used[-1] == "pm_alex"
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

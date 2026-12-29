"""The shortcuts' decisions and the captures they run, the pronunciation table, the error notices, the short tone, and
the start-up's guards, all against fakes."""

import logging
import os
import threading
import time

import pytest

from sloth import texts
from sloth.app import (App, PronunciationTable, ShortTone, bound_capture, capture_for, describe_error, run,
                       startup_enabled)
from sloth.capture import Captured
from sloth.config import CHATTERBOX, KOKORO, Settings
from sloth.speech.pacing import paced
from sloth.speech.segments import Pause, Segment
from sloth.voice import choice
from sloth.voice.engine import GpuUnavailable, ModelMissing
from sloth.voice.voices import voices_for
from sloth.voice.worker_engine import WorkerFailed


class FakeReader:
    def __init__(self):
        self.reading = False
        self.paused = False
        self.calls = []
        self.voices = None
        self.engine_loaded = True

    def start(self, segments, speed):
        self.calls.append(("start", list(segments), speed))
        self.reading, self.paused = True, False

    def stop(self):
        self.calls.append(("stop",))
        self.reading = self.paused = False

    def pause(self):
        self.calls.append(("pause",))
        self.paused = self.reading

    def go_on(self):
        self.calls.append(("go on",))
        self.paused = False

    def try_out(self, segments, speed):
        self.calls.append(("try out", list(segments), speed))

    def set_voices(self, voices):
        self.voices = voices

    def set_engine(self, engine, idle_seconds):
        self.calls.append(("engine", engine, idle_seconds))
        self.reading = self.paused = self.engine_loaded = False

    def warm_up(self):
        self.calls.append(("warm up",))


NO_WINDOW = {"capture_word": lambda: None, "open_pronunciations": lambda word: None}


class Rig:
    def __init__(self, captured=Captured(None, "Olá mundo."), settings=None, capture_delay=0.0, record_error=None,
                 word=Captured(None, "GitHub"), engine=KOKORO, installed=True):
        self.settings = settings or Settings()
        self.reader = FakeReader()
        self.captured = captured
        self.capture_delay = capture_delay
        self.record_error = record_error
        self.word = word  # what the pronunciation shortcut's capture finds
        self.notices, self.beeps, self.records, self.saved, self.opened = [], [], [], [], []
        self.table = {"RAM": "ram"}
        self.installed = installed
        self.app = App(self.settings, self.reader, self.capture, lambda: self.table, self.notices.append,
                       lambda: self.beeps.append(1), self.record,
                       lambda current, name: self.saved.append((current, name)),
                       capture_word=self.capture_word, open_pronunciations=self.opened.append,
                       engine=engine, make_engine=lambda name: f"a new {name}", installed=lambda: self.installed)

    def capture(self):
        time.sleep(self.capture_delay)
        return self.captured

    def capture_word(self):
        time.sleep(self.capture_delay)
        return self.word

    def record(self, captured, segments):
        if self.record_error:
            raise self.record_error
        self.records.append((captured, list(segments)))


def test_press_while_reading_only_stops():
    rig = Rig()
    rig.reader.reading = True
    rig.app.on_hotkey()
    assert rig.reader.calls == [("stop",)] and not rig.beeps and not rig.records


def test_nothing_captured_beeps_and_reads_nothing():
    rig = Rig(captured=None)
    rig.app.on_hotkey()
    assert rig.beeps == [1] and rig.reader.calls == [] and rig.records == []


def test_selection_with_nothing_to_say_beeps():
    rig = Rig(captured=Captured(None, "✅ 🎉"))
    rig.app.on_hotkey()
    assert rig.beeps == [1] and rig.reader.calls == [] and rig.records == []


def test_selection_is_prepared_recorded_and_read_at_the_set_speed():
    rig = Rig(settings=Settings(speed=1.7))
    rig.app.on_hotkey()
    (_, segments, speed), = rig.reader.calls
    assert [s.text for s in segments] == ["Olá mundo."]
    assert speed == 1.7
    assert rig.records == [(rig.captured, segments)] and not rig.beeps


LONG = "uma parte da frase que segue adiante, " * 4 + "e o fim."  # over the opening, with marks to be cut at


def test_a_reading_is_cut_to_the_second_voices_pace_before_it_is_recorded_and_read_and_not_for_kokoro():
    for engine in (KOKORO, CHATTERBOX):
        rig = Rig(captured=Captured(None, LONG), settings=Settings(speed=1.5), engine=engine)
        rig.app.on_hotkey()
        (_, segments, _speed), = rig.reader.calls
        whole = [Segment(LONG, Pause.END)]
        assert segments == (whole if engine == KOKORO else paced(whole, 1.5, rig.settings.pauses_ms))
        assert (len(segments) == 1) == (engine == KOKORO) and rig.records == [(rig.captured, segments)]


def test_pronunciation_table_is_applied():
    rig = Rig(captured=Captured(None, "Mais RAM."))
    rig.app.on_hotkey()
    assert [s.text for s in rig.reader.calls[0][1]] == ["Mais ram."]


def test_recording_can_be_turned_off_and_a_failing_record_does_not_stop_the_reading():
    off = Rig(settings=Settings(keep_last_reading=False))
    off.app.on_hotkey()
    assert off.records == [] and len(off.reader.calls) == 1
    failing = Rig(record_error=OSError("disk full"))
    failing.app.on_hotkey()
    assert len(failing.reader.calls) == 1 and failing.notices == []


def test_a_failing_capture_does_not_raise_and_says_so():
    rig = Rig()
    rig.capture = lambda: (_ for _ in ()).throw(RuntimeError("clipboard"))
    rig.app = App(rig.settings, rig.reader, rig.capture, lambda: {}, rig.notices.append, lambda: None, rig.record,
                  rig.saved.append, **NO_WINDOW)
    rig.app.on_hotkey()
    assert rig.notices == [texts.READING_FAILED] and rig.reader.calls == []


def test_two_presses_at_once_start_one_reading():
    rig = Rig(capture_delay=0.2)
    threads = [threading.Thread(target=rig.app.on_hotkey) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    kinds = [c[0] for c in rig.reader.calls]
    assert kinds in (["start"], ["start", "stop"])
    assert not rig.reader.reading or kinds == ["start"]


def test_set_speed_and_voice_change_save_and_tell_the_reader():
    rig = Rig()
    rig.app.set_speed(1.5)
    rig.app.set_voice("pm_alex")
    assert rig.settings.speed == 1.5 and rig.settings.voice == "pm_alex"
    assert rig.reader.voices == voices_for("pm_alex", "pt-br", "af_heart")
    assert rig.saved == [(rig.settings, "speed"), (rig.settings, "voice")]  # only the key each one changed


def test_set_english_voice_saves_it_alone_and_tells_the_reader():
    rig = Rig()
    rig.app.set_english_voice("bf_emma")
    assert rig.settings.english_voice == "bf_emma"
    assert rig.reader.voices == voices_for("pf_dora", "pt-br", "bf_emma")
    assert rig.saved == [(rig.settings, "english_voice")]


ENGLISH = "The reader opens the file and checks that the settings are valid."


def test_an_english_selection_is_prepared_as_english():
    rig = Rig(captured=Captured(None, ENGLISH))
    rig.app.on_hotkey()
    assert [(s.text, s.language) for s in rig.reader.calls[0][1]] == [(ENGLISH, "en")]


def test_after_choosing_none_the_next_press_prepares_everything_as_portuguese():
    rig = Rig(captured=Captured(None, "It costs $9,000 and the file is in the folder."))
    rig.app.set_english_voice("")
    assert rig.saved == [(rig.settings, "english_voice")] and rig.settings.english_voice == ""
    rig.app.on_hotkey()
    assert [(s.text, s.language) for s in rig.reader.calls[0][1]] == [
        ("It costs 9000 dólares and the file is in the folder.", "pt")]


# The engine: chosen in the tray, and what is said while the second voice loads.

def test_choosing_the_second_voice_changes_the_engine_saves_it_alone_loads_it_and_says_so_once():
    rig = Rig()
    rig.reader.reading = True
    rig.app.set_engine(CHATTERBOX)
    assert rig.reader.calls == [("engine", "a new chatterbox", 1800), ("warm up",)]
    assert rig.reader.voices == choice.reading_voices(CHATTERBOX, rig.settings)
    assert rig.settings.engine == CHATTERBOX and rig.settings.voice == "pf_dora" and rig.app.engine == CHATTERBOX
    assert rig.saved == [(rig.settings, "engine")] and rig.notices == [texts.CHATTERBOX_CHOSEN]
    rig.app.set_engine(CHATTERBOX)  # already in use
    assert len(rig.reader.calls) == 2 and len(rig.saved) == 1 and len(rig.notices) == 1


def test_choosing_a_kokoro_voice_goes_back_to_kokoro_and_says_nothing():
    rig = Rig(settings=Settings(engine=CHATTERBOX), engine=CHATTERBOX)
    rig.app.set_voice("pm_alex")
    assert rig.reader.calls == [("engine", "a new kokoro", 300), ("warm up",)]
    assert rig.reader.voices == voices_for("pm_alex", "pt-br", "af_heart")
    assert rig.settings.engine == KOKORO and rig.settings.voice == "pm_alex" and rig.app.engine == KOKORO
    assert sorted(name for _, name in rig.saved) == ["engine", "voice"] and rig.notices == []


def test_a_voice_chosen_while_kokoro_stands_in_for_the_second_voice_makes_kokoro_the_setting():
    rig = Rig(settings=Settings(engine=CHATTERBOX), engine=KOKORO)
    rig.app.set_voice("pm_alex")
    assert rig.settings.engine == KOKORO and sorted(name for _, name in rig.saved) == ["engine", "voice"]
    assert rig.reader.calls == []  # Kokoro was reading already


def test_the_second_voice_chosen_after_it_was_removed_changes_nothing_and_says_so():
    rig = Rig(installed=False)
    rig.app.set_engine(CHATTERBOX)
    assert rig.reader.calls == [] and rig.saved == [] and rig.settings.engine == rig.app.engine == KOKORO
    assert rig.notices == [texts.CHATTERBOX_NOT_INSTALLED]


def test_a_reading_asked_for_while_the_second_voice_is_not_loaded_says_it_is_loading_and_starts():
    rig = Rig(engine=CHATTERBOX)
    rig.reader.engine_loaded = False
    rig.app.on_hotkey()
    assert rig.notices == [texts.CHATTERBOX_LOADING] and [c[0] for c in rig.reader.calls] == ["start"]
    rig.app.on_hotkey()  # the stop
    assert len(rig.notices) == 1
    rig.reader.engine_loaded = True
    rig.app.on_hotkey()
    assert len(rig.notices) == 1


def test_nothing_is_said_when_nothing_will_be_read_nor_ever_with_kokoro():
    for rig in (Rig(captured=None, engine=CHATTERBOX), Rig(captured=Captured(None, "✅"), engine=CHATTERBOX), Rig()):
        rig.reader.engine_loaded = False
        rig.app.on_hotkey()
        assert rig.notices == []


def test_a_word_tried_out_is_adapted_to_the_engine_and_says_when_the_second_voice_is_loading():
    word = [Segment("GitHub", Pause.END)]
    kokoro = Rig()
    kokoro.reader.engine_loaded = False
    kokoro.app.try_out(word)
    assert kokoro.reader.calls == [("try out", word, 1.3)] and kokoro.notices == []
    rig = Rig(engine=CHATTERBOX)
    rig.reader.engine_loaded = False
    rig.app.try_out([Segment(LONG, Pause.END)])
    assert rig.reader.calls == [("try out", paced([Segment(LONG, Pause.END)], 1.3, rig.settings.pauses_ms), 1.3)]
    assert rig.notices == [texts.CHATTERBOX_LOADING]


def test_going_on_with_a_reading_whose_voice_was_unloaded_meanwhile_says_it_is_loading():
    rig = Rig(engine=CHATTERBOX)
    rig.app.on_hotkey()
    rig.app.on_pause_hotkey()
    rig.reader.engine_loaded = False  # left paused for the idle time
    assert rig.notices == []
    rig.app.on_pause_hotkey()
    assert rig.notices == [texts.CHATTERBOX_LOADING] and rig.reader.calls[-1] == ("go on",)


def test_with_the_second_voice_english_is_told_apart_even_when_kokoro_reads_none():
    rig = Rig(captured=Captured(None, ENGLISH), settings=Settings(english_voice=""), engine=CHATTERBOX)
    rig.app.on_hotkey()
    assert {s.language for s in rig.reader.calls[0][1]} == {"en"}


def test_no_reading_nor_tried_word_starts_in_the_middle_of_a_change_of_engine():
    rig = Rig()
    changing, finish = threading.Event(), threading.Event()
    set_engine = rig.reader.set_engine

    def slow(*args):
        changing.set()
        finish.wait(5)
        set_engine(*args)

    rig.reader.set_engine = slow
    threads = [threading.Thread(target=rig.app.set_engine, args=(CHATTERBOX,)),
               threading.Thread(target=rig.app.on_hotkey),
               threading.Thread(target=rig.app.try_out, args=([Segment("a", Pause.END)],))]
    threads[0].start()
    assert changing.wait(5)
    for t in threads[1:]:
        t.start()
    time.sleep(0.1)
    assert rig.reader.calls == []
    finish.set()
    for t in threads:
        t.join(5)
    assert [c[0] for c in rig.reader.calls][:2] == ["engine", "warm up"] and len(rig.reader.calls) == 4


def test_a_failing_save_does_not_raise():
    rig = Rig()
    rig.app = App(rig.settings, rig.reader, rig.capture, lambda: {}, rig.notices.append, lambda: None, rig.record,
                  lambda s, name: (_ for _ in ()).throw(ValueError("the file could not be read")), **NO_WINDOW)
    rig.app.set_speed(1.1)
    assert rig.settings.speed == 1.1


def test_the_capture_sends_the_configured_chord_and_waits_for_the_configured_shortcut():
    calls = []

    def capture(send_copy):
        calls.append(send_copy())
        return "captured"

    def send_copy(*, chord, held):
        return ("sent", chord, held)

    settings = Settings(hotkey="ctrl+alt+f9", pronunciation_hotkey="ctrl+alt+p", copy_chord="ctrl+insert")
    reading = bound_capture(settings, settings.hotkey, capture, send_copy, lambda combo: ("keys of", combo))
    word = bound_capture(settings, settings.pronunciation_hotkey, capture, send_copy, lambda combo: ("keys of", combo))
    assert reading() == word() == "captured"
    assert calls == [("sent", "ctrl+insert", ("keys of", "ctrl+alt+f9")),
                     ("sent", "ctrl+insert", ("keys of", "ctrl+alt+p"))]  # each waits for its own shortcut's keys


def test_the_capture_of_a_setting_waits_for_the_keys_it_names_at_the_press_after_it_was_changed():
    calls = []

    def send_copy(*, chord, held):
        calls.append(held)
        return True

    settings = Settings()
    reading = capture_for(settings, "hotkey", lambda send_copy: send_copy(), send_copy, lambda combo: combo)
    reading()
    settings.hotkey = "ctrl+alt+l"  # changed in the shortcuts window
    reading()
    assert calls == ["ctrl+shift+space", "ctrl+alt+l"]


# The pronunciation shortcut: the selected word, and the window opened on it.

def test_the_pronunciation_shortcut_opens_the_window_on_the_selected_word_without_the_spaces_around_it():
    rig = Rig(word=Captured(b"<b>GitHub</b>", "  GitHub \r\n"))
    rig.app.on_pronunciation_hotkey()
    assert rig.opened == ["GitHub"]
    assert rig.reader.calls == [] and rig.beeps == [] and rig.records == [] and rig.notices == []


def test_the_pronunciation_shortcut_leaves_a_reading_in_progress_alone():
    rig = Rig()
    rig.reader.reading = True
    rig.app.on_pronunciation_hotkey()
    assert rig.opened == ["GitHub"] and rig.reader.calls == [] and rig.reader.reading


def test_with_nothing_selected_the_window_opens_as_the_tray_item_opens_it_and_no_tone_plays():
    rig = Rig(word=None)  # nothing selected, or the copy could not be sent
    rig.app.on_pronunciation_hotkey()
    assert rig.opened == [None] and rig.beeps == []
    blank = Rig(word=Captured(None, " \n\t"))
    blank.app.on_pronunciation_hotkey()
    assert blank.opened == [None] and blank.beeps == []


@pytest.mark.parametrize("selected", [
    "GitHub\nGitLab", "GitHub\r\nGitLab", "um\u2028dois", "x" * 41, " " + "x" * 41 + " "])
def test_a_selection_that_is_not_a_word_opens_the_window_with_the_left_field_empty(selected):
    rig = Rig(word=Captured(None, selected))
    rig.app.on_pronunciation_hotkey()
    assert rig.opened == [""] and rig.beeps == []


def test_forty_characters_are_still_a_word_and_so_are_several_on_one_line():
    for selected in ("x" * 40, "  " + "x" * 40 + "\n", "Visual Studio Code"):
        rig = Rig(word=Captured(None, selected))
        rig.app.on_pronunciation_hotkey()
        assert rig.opened == [selected.strip()]


def test_a_capture_that_fails_still_opens_the_window_and_is_logged_without_the_text(caplog):
    secret = "seg" + "redo"
    rig = Rig()
    rig.capture_word = lambda: (_ for _ in ()).throw(KeyError(secret))
    rig.app = App(rig.settings, rig.reader, rig.capture, lambda: {}, rig.notices.append, lambda: rig.beeps.append(1),
                  rig.record, rig.saved.append, capture_word=rig.capture_word, open_pronunciations=rig.opened.append)
    with caplog.at_level(logging.INFO):
        rig.app.on_pronunciation_hotkey()
    assert rig.opened == [None] and rig.notices == [] and rig.beeps == []
    assert "KeyError" in caplog.text and secret not in caplog.text


def test_a_window_that_cannot_be_opened_is_logged_and_never_raised(caplog):
    rig = Rig()
    rig.app = App(rig.settings, rig.reader, rig.capture, lambda: {}, rig.notices.append, lambda: None, rig.record,
                  rig.saved.append, capture_word=rig.capture_word,
                  open_pronunciations=lambda word: (_ for _ in ()).throw(RuntimeError("no Tk")))
    with caplog.at_level(logging.ERROR):
        rig.app.on_pronunciation_hotkey()
    assert "RuntimeError" in caplog.text


def test_one_press_at_a_time_is_decided_across_the_reading_and_the_pronunciation_shortcuts():
    rig = Rig(capture_delay=0.1)
    log, lock = [], threading.Lock()

    def traced(name, capture):
        def run():
            with lock:
                log.append((name, "in"))
            try:
                return capture()
            finally:
                with lock:
                    log.append((name, "out"))
        return run

    rig.app._capture = traced("reading", rig.capture)
    rig.app._capture_word = traced("word", rig.capture_word)
    threads = [threading.Thread(target=rig.app.on_hotkey), threading.Thread(target=rig.app.on_pronunciation_hotkey)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(5)
    assert log in ([("reading", "in"), ("reading", "out"), ("word", "in"), ("word", "out")],
                   [("word", "in"), ("word", "out"), ("reading", "in"), ("reading", "out")])
    assert rig.opened == ["GitHub"] and [c[0] for c in rig.reader.calls] == ["start"]


def test_the_window_is_opened_after_the_press_is_decided_so_a_reading_need_not_wait_for_it():
    rig = Rig()
    opening, read = threading.Event(), threading.Event()

    def slow_open(word):  # the first opening waits for the window to be built
        opening.set()
        read.wait(5)

    rig.app._open_pronunciations = slow_open
    fixing = threading.Thread(target=rig.app.on_pronunciation_hotkey)
    fixing.start()
    assert opening.wait(5)
    rig.app.on_hotkey()  # would wait the opening out if it held the press
    read.set()
    fixing.join(5)
    assert [c[0] for c in rig.reader.calls] == ["start"]


# The pause shortcut.

def test_the_pause_shortcut_pauses_a_reading_and_goes_on_with_a_paused_one():
    rig = Rig()
    rig.app.on_hotkey()
    rig.app.on_pause_hotkey()
    assert rig.reader.paused and rig.reader.reading
    rig.app.on_pause_hotkey()
    assert [c[0] for c in rig.reader.calls] == ["start", "pause", "go on"] and not rig.reader.paused
    assert rig.beeps == [] and rig.notices == [] and len(rig.records) == 1  # nothing captured, nothing written again


def test_the_pause_shortcut_with_nothing_being_read_does_nothing_at_all():
    rig = Rig()
    rig.app._capture = rig.app._capture_word = lambda: pytest.fail("a pause captures nothing")
    rig.app.on_pause_hotkey()
    assert rig.reader.calls == [] and rig.beeps == [] and rig.notices == [] and rig.opened == []


def test_the_reading_shortcut_stops_a_paused_reading_for_good():
    rig = Rig()
    rig.app.on_hotkey()
    rig.app.on_pause_hotkey()
    rig.app.on_hotkey()
    assert [c[0] for c in rig.reader.calls] == ["start", "pause", "stop"] and not rig.reader.reading


def test_two_pause_presses_at_once_are_decided_one_at_a_time():
    rig = Rig()
    rig.app.on_hotkey()
    log, lock = [], threading.Lock()
    pause, go_on = rig.reader.pause, rig.reader.go_on

    def traced(name, action):
        def run():
            with lock:
                log.append((name, "in"))
            time.sleep(0.05)  # widens the window a second press would slip into without the press lock
            action()
            with lock:
                log.append((name, "out"))
        return run

    rig.reader.pause, rig.reader.go_on = traced("pause", pause), traced("go on", go_on)
    threads = [threading.Thread(target=rig.app.on_pause_hotkey) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(5)
    assert log == [("pause", "in"), ("pause", "out"), ("go on", "in"), ("go on", "out")]
    assert not rig.reader.paused and rig.reader.reading


def test_a_pause_press_waits_for_a_reading_press_being_decided():
    rig = Rig(capture_delay=0.1)
    reading = threading.Thread(target=rig.app.on_hotkey)
    reading.start()
    assert wait_until(lambda: rig.app._press.locked())
    rig.app.on_pause_hotkey()  # decided once the reading has started, so it pauses it
    reading.join(5)
    assert [c[0] for c in rig.reader.calls] == ["start", "pause"]


def wait_until(condition, timeout=2.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if condition():
            return True
        time.sleep(0.002)
    return False


class FakeTray:
    def __init__(self):
        self.notices, self.menus, self.ran, self.stopped = [], [], False, False

    def notify(self, message):
        self.notices.append(message)

    def set_menu(self, source):
        self.menus.append(source)

    def run(self):
        self.ran = True

    def stop(self):
        self.stopped = True


def test_a_start_that_fails_is_logged_and_said_and_the_tray_still_offers_to_quit(caplog):
    tray = FakeTray()

    def start():
        raise RuntimeError("no LOCALAPPDATA")

    with caplog.at_level(logging.ERROR):
        assert run(tray, start) == 0
    assert tray.notices == [texts.START_FAILED] and tray.ran
    assert [entry.label for entry in tray.menus[-1]()] == [texts.MENU_QUIT]
    tray.menus[-1]()[0].action()
    assert tray.stopped and "could not start" in caplog.text


def test_a_start_that_works_runs_the_tray_and_then_stops_what_it_started():
    tray, order = FakeTray(), []

    def start():
        order.append("start")
        return lambda: order.append(("stopped after the tray", tray.ran))

    assert run(tray, start) == 0
    assert order == ["start", ("stopped after the tray", True)] and tray.notices == []


def test_a_tray_that_fails_is_logged_and_still_stops_what_was_started(caplog):
    tray, order = FakeTray(), []
    tray.run = lambda: (_ for _ in ()).throw(OSError("no shell"))
    with caplog.at_level(logging.ERROR):
        assert run(tray, lambda: lambda: order.append("stopped")) == 1
    assert order == ["stopped"] and "tray" in caplog.text


def test_pronunciation_file_change_is_seen_on_the_next_press(tmp_path):
    path = tmp_path / "pronuncias.txt"
    table = PronunciationTable(path)
    assert "zzword" not in table()
    path.write_text("zzword = zê zê\n", encoding="utf-8")
    os.utime(path, (1, 1))
    assert table()["zzword"] == "zê zê"
    path.write_text("zzword = outro\n", encoding="utf-8")
    os.utime(path, (2, 2))
    assert table()["zzword"] == "outro"
    path.unlink()
    assert "zzword" not in table()


def test_owner_lines_win_over_the_built_in_table(tmp_path):
    from sloth.speech.pronounce import builtin_pronunciations

    word = next(iter(builtin_pronunciations()))
    path = tmp_path / "p.txt"
    path.write_text(f"{word} = meu jeito\n", encoding="utf-8")
    assert PronunciationTable(path)()[word] == "meu jeito"


def test_the_owners_word_replaces_the_shipped_word_in_another_capitalisation(tmp_path):
    from sloth.speech.pronounce import apply_pronunciations

    path = tmp_path / "p.txt"
    path.write_text("github = guit rabe\n", encoding="utf-8")
    table = PronunciationTable(path)()
    assert "GitHub" not in table and table["github"] == "guit rabe"
    assert apply_pronunciations("o GitHub", table) == "o guit rabe"


def test_unreadable_pronunciation_file_means_the_built_in_table(tmp_path):
    path = tmp_path / "p.txt"
    path.write_bytes(b"\xff\xfe\x00 = \xff\n")
    from sloth.speech.pronounce import builtin_pronunciations

    assert PronunciationTable(path)() == builtin_pronunciations()


def test_an_unreadable_pronunciation_file_is_said_once_per_change(tmp_path):
    path, notices = tmp_path / "p.txt", []
    table = PronunciationTable(path, notices.append)
    path.write_bytes(b"\xff = x\n")
    os.utime(path, (1, 1))
    table()
    table()  # the same file: not said again at every press
    assert notices == [texts.PRONUNCIATIONS_UNREADABLE]
    path.write_bytes(b"\xff = y\n")
    os.utime(path, (2, 2))
    table()
    assert notices == [texts.PRONUNCIATIONS_UNREADABLE] * 2
    path.write_text("RAM = rame\n", encoding="utf-8")
    os.utime(path, (3, 3))
    assert table()["RAM"] == "rame" and len(notices) == 2


def test_a_notice_that_cannot_be_shown_does_not_stop_the_table(tmp_path):
    path = tmp_path / "p.txt"
    path.write_bytes(b"\xff = x\n")
    table = PronunciationTable(path, lambda message: 1 / 0)
    from sloth.speech.pronounce import builtin_pronunciations

    assert table() == builtin_pronunciations()


def test_each_reader_error_becomes_its_tray_message(monkeypatch):
    monkeypatch.setenv("SLOTH_LANG", "pt")

    class PortAudioError(Exception):
        __module__ = "sounddevice"

    class InvalidArgument(Exception):
        __module__ = "onnxruntime.capi.onnxruntime_pybind11_state"

    assert describe_error(GpuUnavailable("x")) == "Não consegui usar a placa de vídeo"
    assert describe_error(ModelMissing("x")) == texts.MODEL_MISSING
    assert describe_error(PortAudioError("x")) == texts.NO_SOUND
    assert describe_error(InvalidArgument("cuda")) == "Não consegui usar a placa de vídeo"
    assert describe_error(WorkerFailed("x")) == texts.CHATTERBOX_FAILED
    assert describe_error(ValueError("x")) == texts.READING_FAILED


def test_notices_are_in_english_when_the_language_is_english(monkeypatch):
    monkeypatch.setenv("SLOTH_LANG", "en")
    assert describe_error(GpuUnavailable("x")) == "I could not use the graphics card"
    assert describe_error(ValueError("x")) == "I could not read this text"


def test_failures_are_logged_without_the_text_they_were_reading(caplog):
    secret = "seg" + "redo"  # built here, so no source line a trace quotes holds it

    def broken_capture():
        raise KeyError(secret)

    rig = Rig()
    rig.app = App(rig.settings, rig.reader, broken_capture, lambda: {}, rig.notices.append, lambda: None, rig.record,
                  rig.saved.append, **NO_WINDOW)
    with caplog.at_level(logging.INFO):
        rig.app.on_hotkey()
        rig.app.on_error(ValueError(f"Nothing to synthesize, {secret!r} produced no phonemes"))
    assert "KeyError" in caplog.text and "ValueError" in caplog.text
    assert secret not in caplog.text
    assert rig.notices == [texts.READING_FAILED, texts.READING_FAILED]


def test_the_error_handler_notifies_and_never_raises(monkeypatch):
    monkeypatch.setenv("SLOTH_LANG", "pt")
    rig = Rig()
    rig.app.on_error(GpuUnavailable("x"))
    assert rig.notices == ["Não consegui usar a placa de vídeo"]
    rig.app = App(rig.settings, rig.reader, rig.capture, lambda: {}, lambda m: 1 / 0, lambda: None, rig.record,
                  rig.saved.append, **NO_WINDOW)
    rig.app.on_error(ValueError("x"))


def test_a_file_saved_with_a_byte_order_mark_still_teaches_its_first_line(tmp_path):
    path = tmp_path / "p.txt"
    path.write_bytes(b"\xef\xbb\xbfRAM = rame\n")
    assert PronunciationTable(path)()["RAM"] == "rame"


def test_a_registry_error_reading_the_startup_mark_is_not_fatal():
    def refused():
        raise PermissionError("registry")

    assert startup_enabled(refused) is False
    assert startup_enabled(lambda: True) is True


class FakePlayer:
    def __init__(self, log, hold=None):
        self.log, self.hold = log, hold

    def resume(self):
        self.log.append("resume")

    def play(self, samples):
        self.log.append("play")
        if self.hold:
            self.hold.wait(2)
        return True

    def silence(self, ms):
        self.log.append(("silence", ms))
        return True

    def close(self):
        self.log.append("close")

    def drain(self):
        self.log.append("drain")


def test_the_short_tone_plays_then_releases_the_device_once_it_has_been_heard():
    log = []
    ShortTone(lambda: FakePlayer(log), lambda work: work())()
    assert log == ["resume", "play", "drain"]  # a close would abort, cutting what the device still holds


def test_a_tone_asked_for_while_one_sounds_is_skipped():
    log, release = [], threading.Event()
    tone = ShortTone(lambda: FakePlayer(log, release), lambda work: work())
    first = threading.Thread(target=tone)
    first.start()
    while "play" not in log:
        time.sleep(0.005)
    tone()  # skipped: returns at once without touching a player
    release.set()
    first.join()
    assert log == ["resume", "play", "drain"]


def test_a_failing_player_does_not_raise_and_still_releases_the_device():
    log = []

    class Broken(FakePlayer):
        def play(self, samples):
            raise OSError("no device")

    ShortTone(lambda: Broken(log), lambda work: work())()
    assert log == ["resume", "drain"]

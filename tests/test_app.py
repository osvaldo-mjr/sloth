"""The shortcut's decision, the pronunciation table, the error notices, the short tone, and the start-up's guards, all
against fakes."""

import logging
import os
import threading
import time

import pytest

from sloth import texts
from sloth.app import (App, PronunciationTable, ShortTone, bound_capture, describe_error, run, start_listener,
                       startup_enabled)
from sloth.capture import Captured
from sloth.config import Settings
from sloth.voice.engine import GpuUnavailable, ModelMissing


class FakeReader:
    def __init__(self):
        self.reading = False
        self.calls = []
        self.voice = None

    def start(self, segments, speed):
        self.calls.append(("start", list(segments), speed))
        self.reading = True

    def stop(self):
        self.calls.append(("stop",))
        self.reading = False

    def set_voice(self, voice):
        self.voice = voice


class Rig:
    def __init__(self, captured=Captured(None, "Olá mundo."), settings=None, capture_delay=0.0, record_error=None):
        self.settings = settings or Settings()
        self.reader = FakeReader()
        self.captured = captured
        self.capture_delay = capture_delay
        self.record_error = record_error
        self.notices, self.beeps, self.records, self.saved = [], [], [], []
        self.table = {"RAM": "ram"}
        self.app = App(self.settings, self.reader, self.capture, lambda: self.table, self.notices.append,
                       lambda: self.beeps.append(1), self.record, lambda current, name: self.saved.append((current, name)))

    def capture(self):
        time.sleep(self.capture_delay)
        return self.captured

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
    rig.app = App(rig.settings, rig.reader, rig.capture, lambda: {}, rig.notices.append, lambda: None, rig.record, rig.saved.append)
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
    assert rig.reader.voice == "pm_alex"
    assert rig.saved == [(rig.settings, "speed"), (rig.settings, "voice")]  # only the key each one changed


def test_a_failing_save_does_not_raise():
    rig = Rig()
    rig.app = App(rig.settings, rig.reader, rig.capture, lambda: {}, rig.notices.append, lambda: None, rig.record,
                  lambda s, name: (_ for _ in ()).throw(ValueError("the file could not be read")))
    rig.app.set_speed(1.1)
    assert rig.settings.speed == 1.1


def test_the_capture_sends_the_configured_chord_and_waits_for_the_configured_shortcut():
    calls = []

    def capture(send_copy):
        calls.append(send_copy())
        return "captured"

    def send_copy(*, chord, held):
        return ("sent", chord, held)

    capture_now = bound_capture(Settings(hotkey="ctrl+alt+f9", copy_chord="ctrl+insert"), capture, send_copy,
                                lambda combo: ("keys of", combo))
    assert capture_now() == "captured"
    assert calls == [("sent", "ctrl+insert", ("keys of", "ctrl+alt+f9"))]


class FakeListener:
    def __init__(self, error=None):
        self.error = error

    def start(self):
        if self.error:
            raise self.error


def test_a_shortcut_taken_by_another_program_says_where_to_change_it(monkeypatch):
    from sloth.win.keys import HotkeyTaken

    monkeypatch.setenv("SLOTH_LANG", "pt")
    notices = []
    start_listener(FakeListener(HotkeyTaken(1409, "taken")), notices.append, "ctrl+alt+f9")
    (notice,) = notices
    assert "ctrl+alt+f9" in notice and r"%APPDATA%\Sloth\config.json" in notice and "feche e abra o Sloth" in notice


def test_any_other_failure_of_the_shortcut_is_logged_and_said(caplog):
    notices = []
    with caplog.at_level(logging.WARNING):
        start_listener(FakeListener(TimeoutError("no answer")), notices.append, "ctrl+alt+f9")
    assert notices == [texts.HOTKEY_FAILED.format(hotkey="ctrl+alt+f9")]
    assert "TimeoutError" in caplog.text


def test_a_listener_that_starts_says_nothing():
    notices = []
    start_listener(FakeListener(), notices.append, "ctrl+alt+f9")
    assert notices == []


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
    assert describe_error(ValueError("x")) == texts.READING_FAILED


def test_notices_are_in_english_when_the_language_is_english(monkeypatch):
    from sloth.win.keys import HotkeyTaken

    monkeypatch.setenv("SLOTH_LANG", "en")
    notices = []
    start_listener(FakeListener(HotkeyTaken(1409, "taken")), notices.append, "ctrl+alt+f9")
    (notice,) = notices
    assert notice.startswith("The shortcut ctrl+alt+f9 is already used by another program.")
    assert r"%APPDATA%\Sloth\config.json" in notice
    assert describe_error(GpuUnavailable("x")) == "I could not use the graphics card"
    assert describe_error(ValueError("x")) == "I could not read this text"


def test_failures_are_logged_without_the_text_they_were_reading(caplog):
    secret = "seg" + "redo"  # built here, so no source line a trace quotes holds it

    def broken_capture():
        raise KeyError(secret)

    rig = Rig()
    rig.app = App(rig.settings, rig.reader, broken_capture, lambda: {}, rig.notices.append, lambda: None, rig.record,
                  rig.saved.append)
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
    rig.app = App(rig.settings, rig.reader, rig.capture, lambda: {}, lambda m: 1 / 0, lambda: None, rig.record, rig.saved.append)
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

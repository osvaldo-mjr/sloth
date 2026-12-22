"""The shortcut's decision, the pronunciation table, the error notices and the short tone, all against fakes."""

import logging
import os
import threading
import time

import pytest

from sloth import texts
from sloth.app import App, PronunciationTable, ShortTone, describe_error, startup_enabled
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
                       lambda: self.beeps.append(1), self.record, self.saved.append)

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
    assert rig.reader.voice == "pm_alex" and len(rig.saved) == 2 and rig.saved[-1] is rig.settings


def test_a_failing_save_does_not_raise():
    rig = Rig()
    rig.app = App(rig.settings, rig.reader, rig.capture, lambda: {}, rig.notices.append, lambda: None, rig.record,
                  lambda s: (_ for _ in ()).throw(OSError("read-only")))
    rig.app.set_speed(1.1)
    assert rig.settings.speed == 1.1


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


def test_unreadable_pronunciation_file_means_the_built_in_table(tmp_path):
    path = tmp_path / "p.txt"
    path.write_bytes(b"\xff\xfe\x00 = \xff\n")
    from sloth.speech.pronounce import builtin_pronunciations

    assert PronunciationTable(path)() == builtin_pronunciations()


def test_each_reader_error_becomes_its_tray_message():
    class PortAudioError(Exception):
        __module__ = "sounddevice"

    class InvalidArgument(Exception):
        __module__ = "onnxruntime.capi.onnxruntime_pybind11_state"

    assert describe_error(GpuUnavailable("x")) == "Não consegui usar a placa de vídeo"
    assert describe_error(ModelMissing("x")) == texts.MODEL_MISSING
    assert describe_error(PortAudioError("x")) == texts.NO_SOUND
    assert describe_error(InvalidArgument("cuda")) == "Não consegui usar a placa de vídeo"
    assert describe_error(ValueError("x")) == texts.READING_FAILED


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


def test_the_error_handler_notifies_and_never_raises():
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


def test_the_short_tone_plays_then_pads_with_silence_then_releases_the_device():
    log = []
    ShortTone(lambda: FakePlayer(log), lambda work: work())()
    assert log == ["resume", "play", ("silence", 100), "close"]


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
    assert log == ["resume", "play", ("silence", 100), "close"]


def test_a_failing_player_does_not_raise_and_still_closes():
    log = []

    class Broken(FakePlayer):
        def play(self, samples):
            raise OSError("no device")

    ShortTone(lambda: Broken(log), lambda work: work())()
    assert log == ["resume", "close"]

"""The wiring of the program and the decision a press of the shortcut takes: stop, or capture, prepare and read."""

from __future__ import annotations

import logging
import sys
import threading
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

import numpy as np

from sloth import logfile, paths, texts
from sloth.capture import Captured
from sloth.config import Settings
from sloth.speech import prepare
from sloth.speech.pronounce import builtin_pronunciations, parse_pronunciations
from sloth.speech.segments import Segment
from sloth.voice.engine import SAMPLE_RATE, ModelMissing, is_card_failure

_log = logging.getLogger(__name__)


class PronunciationTable:
    """The built-in table updated with the owner's file, which is read again whenever it changed on disk."""

    def __init__(self, user_file: Path) -> None:
        self._file = user_file
        self._builtin = builtin_pronunciations()
        self._stamp: tuple[int, int] | None | str = "unread"
        self._table: dict[str, str] = dict(self._builtin)

    def __call__(self) -> Mapping[str, str]:
        try:
            status = self._file.stat()
            stamp: tuple[int, int] | None = (status.st_mtime_ns, status.st_size)
        except OSError:
            stamp = None
        if stamp != self._stamp:
            self._stamp = stamp
            table = dict(self._builtin)
            if stamp is not None:
                try:
                    table.update(parse_pronunciations(self._file.read_text(encoding="utf-8-sig")))
                except (OSError, ValueError):
                    _log.warning("the pronunciation file could not be read", exc_info=True)
            self._table = table
        return self._table


def _from_package(error: BaseException, package: str) -> bool:
    return any(cls.__module__.split(".")[0] == package for cls in type(error).__mro__)


def describe_error(error: BaseException) -> str:
    """The notice a reader error becomes."""
    if is_card_failure(error):
        return texts.NO_GPU
    if isinstance(error, ModelMissing):
        return texts.MODEL_MISSING
    if _from_package(error, "sounddevice"):
        return texts.NO_SOUND
    return texts.READING_FAILED


def beep_samples() -> np.ndarray:
    """120 ms of a quiet 440 Hz tone, faded in and out over 8 ms so it does not click."""
    count = SAMPLE_RATE * 120 // 1000
    wave = np.sin(2 * np.pi * 440 * np.arange(count) / SAMPLE_RATE)
    fade = SAMPLE_RATE * 8 // 1000
    envelope = np.ones(count)
    envelope[:fade] = np.linspace(0, 1, fade)
    envelope[-fade:] = np.linspace(1, 0, fade)
    return (0.2 * wave * envelope).astype(np.float32)


class ShortTone:
    """The short sound for "nothing to read": a player of its own, opened for the tone and closed right after it."""

    def __init__(self, make_player: Callable[[], object], start_thread: Callable[[Callable[[], None]], None] | None = None) -> None:
        self._make_player = make_player
        self._start = start_thread or (lambda work: threading.Thread(target=work, name="sloth-beep", daemon=True).start())
        self._busy = threading.Lock()

    def __call__(self) -> None:
        self._start(self.play_now)

    def play_now(self) -> None:
        if not self._busy.acquire(blocking=False):
            return  # a tone is already sounding: this one is skipped
        try:
            player = self._make_player()
            try:
                player.resume()
                player.play(beep_samples())
                player.silence(100)  # so the tail of the tone is not cut by closing the stream
            finally:
                player.close()
        except Exception:
            _log.warning("the short sound could not be played", exc_info=True)
        finally:
            self._busy.release()


def startup_enabled(enabled: Callable[[], bool]) -> bool:
    try:
        return enabled()
    except OSError:
        _log.warning("the start-with-Windows setting could not be read", exc_info=True)
        return False


class App:
    def __init__(
        self,
        settings: Settings,
        reader,
        capture: Callable[[], Captured | None],
        pronunciations: Callable[[], Mapping[str, str]],
        notify: Callable[[str], None],
        beep: Callable[[], None],
        record: Callable[[Captured, Sequence[Segment]], None],
        save: Callable[[Settings], None],
    ) -> None:
        self.settings = settings
        self._reader = reader
        self._capture = capture
        self._pronunciations = pronunciations
        self._notify = notify
        self._beep = beep
        self._record = record
        self._save = save
        self._press = threading.Lock()  # one press is decided at a time, from the stop to the start

    def on_hotkey(self) -> None:
        with self._press:
            if self._reader.reading:
                self._reader.stop()
                return
            try:
                captured = self._capture()
                if captured is None:
                    self._beep()
                    return
                segments = prepare(captured.html, captured.text, self._pronunciations())
            except Exception as error:
                # Traced without the message: an error raised while preparing may quote the text.
                _log.error("the selection could not be captured or prepared\n%s", logfile.trace(error))
                self._say(texts.READING_FAILED)
                return
            if not segments:
                self._beep()
                return
            if self.settings.keep_last_reading:
                try:
                    self._record(captured, segments)
                except Exception as error:
                    _log.warning("the last reading could not be written\n%s", logfile.trace(error))
            self._reader.start(segments, self.settings.speed)

    def on_error(self, error: Exception) -> None:
        """Called by the reader on its own thread: logs the error without its message, which may quote the text being
        read, and says what went wrong."""
        _log.warning("a reading failed\n%s", logfile.trace(error))
        self._say(describe_error(error))

    def set_speed(self, speed: float) -> None:
        self.settings.speed = speed
        self._persist()

    def set_voice(self, voice: str) -> None:
        self.settings.voice = voice
        self._reader.set_voice(voice)
        self._persist()

    def _persist(self) -> None:
        try:
            self._save(self.settings)
        except Exception:
            _log.warning("the settings could not be saved", exc_info=True)

    def _say(self, message: str) -> None:
        try:
            self._notify(message)
        except Exception:
            _log.warning("a notice could not be shown", exc_info=True)


def main() -> int:
    from sloth.capture import capture_selection
    from sloth.config import load_settings, save_settings
    from sloth.last_reading import write_last_reading
    from sloth.models import MODEL_FILES
    from sloth.tray import Tray, menu_entries, open_last_reading, open_pronunciations
    from sloth.voice.engine import KokoroEngine
    from sloth.voice.player import Player
    from sloth.voice.reader import Reader
    from sloth.win import instance, startup
    from sloth.win.keys import HotkeyListener, HotkeyTaken
    from sloth.win.power import never_throttle

    logfile.set_up(paths.log_file(), sys.stderr)  # under pythonw sys.stderr is None: then only the file
    if not instance.acquire():
        return 0
    never_throttle()

    tray = Tray()
    config_path = paths.config_file()
    settings, unusable = load_settings(config_path)
    if unusable:
        tray.notify(texts.SETTINGS_RESET)

    models = paths.models_dir()
    model = next(models / f.name for f in MODEL_FILES if f.name.endswith(".onnx"))
    voices = next(models / f.name for f in MODEL_FILES if f.name.endswith(".bin"))
    engine = KokoroEngine(model, voices, settings.voice, settings.language)
    beep = ShortTone(Player)  # its own player each time, so it never cuts or waits for a reading
    reader_holder: list[App] = []
    reader = Reader(engine, Player(), settings.pauses_ms, settings.idle_minutes * 60,
                    on_error=lambda error: reader_holder[0].on_error(error))

    app = App(settings, reader, capture_selection, PronunciationTable(paths.pronunciations_file()), tray.notify, beep,
              lambda captured, segments: write_last_reading(paths.last_reading_file(), captured, segments),
              lambda current: save_settings(config_path, current))
    reader_holder.append(app)
    tray.set_menu(lambda: menu_entries(
        settings, engine_voices(engine), startup_enabled(startup.enabled),
        app.set_speed, app.set_voice,
        lambda: open_pronunciations(paths.pronunciations_file(), tray.notify),
        lambda: open_last_reading(paths.last_reading_file(), tray.notify),
        lambda: startup.set_enabled(not startup_enabled(startup.enabled)),
        tray.stop,
    ))

    reader.warm_up()
    listener = HotkeyListener(settings.hotkey, app.on_hotkey)
    try:
        listener.start()
    except HotkeyTaken:
        tray.notify(texts.HOTKEY_TAKEN.format(hotkey=settings.hotkey))
    try:
        tray.run()
    finally:
        listener.stop()
        reader.shutdown()
    return 0


def engine_voices(engine) -> list[str]:
    try:
        return engine.voices()
    except Exception:
        _log.warning("the voices could not be listed", exc_info=True)
        return []

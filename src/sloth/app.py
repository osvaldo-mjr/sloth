"""The wiring of the program and the decision a press of each shortcut takes: for the reading's, stop, or capture,
prepare and read; for the pronunciation shortcut's, capture the selected word and open the pronunciations window on
it; for the pause shortcut's, pause the reading or go on with it."""

from __future__ import annotations

import functools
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
from sloth.speech.pronounce import builtin_pronunciations, merge_pronunciations, parse_pronunciations
from sloth.speech.segments import Segment
from sloth.voice.engine import SAMPLE_RATE, ModelMissing, is_card_failure

_log = logging.getLogger(__name__)
_LONGEST_WORD = 40  # characters: a selection longer than this is not a word to teach


class PronunciationTable:
    """The built-in table with the owner's file over it, word by word (`merge_pronunciations`), read again whenever it
    changed on disk. A file that cannot be read is said with `notify` once per change of it, since it is read only
    when it changed."""

    def __init__(self, user_file: Path, notify: Callable[[str], None] = lambda message: None,
                 builtin: Mapping[str, str] | None = None) -> None:
        self._file = user_file
        self._notify = notify
        self._builtin = dict(builtin_pronunciations() if builtin is None else builtin)
        self._stamp: tuple[int, int] | None | str = "unread"
        self._table: dict[str, str] = dict(self._builtin)
        self._lock = threading.Lock()  # a press and the pronunciations window may ask at the same time

    def __call__(self) -> Mapping[str, str]:
        with self._lock:
            return self._current()

    def _current(self) -> Mapping[str, str]:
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
                    table = merge_pronunciations(
                        self._builtin, parse_pronunciations(self._file.read_text(encoding="utf-8-sig")))
                except (OSError, ValueError):
                    _log.warning("the pronunciation file could not be read", exc_info=True)
                    try:
                        self._notify(texts.PRONUNCIATIONS_UNREADABLE)
                    except Exception:
                        _log.warning("a notice could not be shown", exc_info=True)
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
    """The short sound for "nothing to read": a player of its own, opened for the tone and given back once it is heard."""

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
            finally:
                player.drain()  # not close: that aborts the stream and cuts what the device has not played yet
        except Exception:
            _log.warning("the short sound could not be played", exc_info=True)
        finally:
            self._busy.release()


def selected_word(captured: Captured | None) -> str | None:
    """What the pronunciation shortcut opens the window on: the selection as plain text without the spaces around it;
    "" when that is not a word (more than one line, or longer than `_LONGEST_WORD`); None when nothing was selected,
    and the window then opens as the tray item opens it."""
    if captured is None or not captured.text.strip():
        return None
    word = captured.text.strip()
    if len(word) > _LONGEST_WORD or len(word.splitlines()) > 1:
        return ""
    return word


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
        save: Callable[[Settings, str], None],  # the settings and the name of the one key that changed
        *,
        capture_word: Callable[[], Captured | None],  # the capture of the pronunciation shortcut, waiting for its keys
        open_pronunciations: Callable[[str | None], None],  # the window, on a word, on "", or as the tray opens it
    ) -> None:
        self.settings = settings
        self._reader = reader
        self._capture = capture
        self._pronunciations = pronunciations
        self._notify = notify
        self._beep = beep
        self._record = record
        self._save = save
        self._capture_word = capture_word
        self._open_pronunciations = open_pronunciations
        self._press = threading.Lock()  # one press of any shortcut is decided at a time, from the stop to the start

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

    def on_pronunciation_hotkey(self) -> None:
        """The selected word captured and the pronunciations window opened on it. A reading in progress goes on;
        nothing is read, no tone is played and the last reading is not written."""
        with self._press:
            try:
                word = selected_word(self._capture_word())
            except Exception as error:
                # Traced without the message, which may quote the selection; the window still opens, as the tray's.
                _log.error("the selection could not be captured for the pronunciations window\n%s",
                           logfile.trace(error))
                word = None
        # Outside the press: the first opening waits for the window to be built, and a reading need not wait for that.
        try:
            self._open_pronunciations(word)
        except Exception as error:
            _log.error("the pronunciations window could not be opened\n%s", logfile.trace(error))

    def on_pause_hotkey(self) -> None:
        """Pauses the reading, or goes on with a paused one. With nothing being read nothing happens: no tone, no
        notice. Nothing is captured, so the keys need not be let go first."""
        with self._press:
            if self._reader.paused:
                self._reader.go_on()
            elif self._reader.reading:
                self._reader.pause()

    def on_error(self, error: Exception) -> None:
        """Called by the reader on its own thread: logs the error without its message, which may quote the text being
        read, and says what went wrong."""
        _log.warning("a reading failed\n%s", logfile.trace(error))
        self._say(describe_error(error))

    def set_speed(self, speed: float) -> None:
        self.settings.speed = speed
        self._persist("speed")

    def set_voice(self, voice: str) -> None:
        self.settings.voice = voice
        self._reader.set_voice(voice)
        self._persist("voice")

    def _persist(self, name: str) -> None:
        try:
            self._save(self.settings, name)
        except Exception:
            _log.warning("the settings could not be saved", exc_info=True)

    def _say(self, message: str) -> None:
        try:
            self._notify(message)
        except Exception:
            _log.warning("a notice could not be shown", exc_info=True)


def bound_capture(settings: Settings, hotkey: str, capture=None, send_copy=None,
                  held_keys=None) -> Callable[[], Captured | None]:
    """The capture a press of the shortcut `hotkey` runs: `capture_selection` with a `send_copy` that sends the
    settings' copy chord and waits for the keys of `hotkey`, the shortcut that was pressed, to be let go."""
    if capture is None:
        from sloth.capture import capture_selection as capture
    if send_copy is None or held_keys is None:
        from sloth.win import keys

        send_copy, held_keys = send_copy or keys.send_copy, held_keys or keys.held_keys
    send = functools.partial(send_copy, chord=settings.copy_chord, held=held_keys(hotkey))
    return lambda: capture(send_copy=send)


def start_listener(listener, notify: Callable[[str], None], hotkey: str) -> None:
    """Starts the shortcut. One that cannot be had is said, never raised: the tray still works without it."""
    from sloth.win.keys import HotkeyTaken

    try:
        listener.start()
    except HotkeyTaken:
        _log.warning("the shortcut %s is taken by another program", hotkey)
        notify(texts.HOTKEY_TAKEN.format(hotkey=hotkey))
    except Exception:
        _log.exception("the shortcut %s could not be started", hotkey)
        notify(texts.HOTKEY_FAILED.format(hotkey=hotkey))


def start_shortcuts(settings: Settings, make_listener, notify: Callable[[str], None], on_reading: Callable[[], None],
                    on_pronunciation: Callable[[], None], on_pause: Callable[[], None]) -> list:
    """The reading's, the pronunciation and the pause shortcuts, in that order, each started with `start_listener`;
    the listeners to stop when the program ends. A setting that names the combination of one before it is said and not
    started: the earlier one keeps it."""
    from sloth.win.keys import parse_combo

    listeners = []
    kept: dict[tuple[int, int], str] = {}  # each combination started so far, and the setting that has it
    for name, on_press in (("hotkey", on_reading), ("pronunciation_hotkey", on_pronunciation),
                           ("pause_hotkey", on_pause)):
        combo = getattr(settings, name)
        other = kept.setdefault(parse_combo(combo), name)
        if other != name:
            _log.warning("the shortcut %s of %s is %s's; it is not started", combo, name, other)
            notify(texts.HOTKEY_SAME_AS_ANOTHER.format(hotkey=combo, setting=name, other=other))
            continue
        listeners.append(make_listener(combo, on_press))
        start_listener(listeners[-1], notify, combo)
    return listeners


def run(tray, start: Callable[[], Callable[[], None]]) -> int:
    """Sets the program up with `start`, which returns what stops it, and runs the tray until Quit.

    A start that fails is logged and said, and the tray still runs, offering only Quit: under pythonw there is no
    window to die in, so a program that ended here would end in silence.
    """
    from sloth.tray import MenuEntry

    stop: Callable[[], None] | None = None
    try:
        stop = start()
    except Exception:
        _log.exception("the program could not start")
        tray.notify(texts.START_FAILED)
        tray.set_menu(lambda: [MenuEntry(texts.MENU_QUIT, tray.stop)])
    try:
        tray.run()
    except Exception:
        _log.exception("the tray icon stopped")
        return 1
    finally:
        if stop is not None:
            stop()
    return 0


def main() -> int:
    logfile.set_up(paths.log_file(), sys.stderr)  # under pythonw sys.stderr is None: then only the file
    from sloth.tray import Tray
    from sloth.win import instance

    if not instance.acquire():
        _log.info("another copy of Sloth is already running; this one ends")
        return 0
    tray = Tray()
    return run(tray, lambda: _start(tray))


def _start(tray) -> Callable[[], None]:
    """Everything between the tray and its loop: settings, voice, reader, pronunciations window, menu and the
    shortcuts. Returns what stops them."""
    from sloth.config import load_settings, save_setting, write_defaults
    from sloth.last_reading import drop_if_not_kept, write_last_reading
    from sloth.models import voice_files
    from sloth.pronunciation_screen import Screen
    from sloth.pronunciation_window import PronunciationWindow
    from sloth.tray import menu_entries, open_last_reading, open_pronunciations
    from sloth.voice.engine import KokoroEngine
    from sloth.voice.player import Player
    from sloth.voice.reader import Reader
    from sloth.win import startup
    from sloth.win.keys import HotkeyListener
    from sloth.win.power import never_throttle

    never_throttle()
    config_path = paths.config_file()
    try:
        write_defaults(config_path)  # the first time, so the file the notices name is there to be edited
    except OSError:
        _log.warning("the settings file could not be written", exc_info=True)
    settings, unusable = load_settings(config_path)
    if unusable:
        tray.notify(texts.SETTINGS_RESET)
    try:
        drop_if_not_kept(paths.last_reading_file(), settings.keep_last_reading)
    except OSError:
        _log.warning("the old last reading could not be deleted", exc_info=True)

    model, voices = voice_files(paths.models_dir())
    engine = KokoroEngine(model, voices, settings.voice, settings.language)
    beep = ShortTone(Player)  # its own player each time, so it never cuts or waits for a reading
    reader_holder: list[App] = []
    reader = Reader(engine, Player(), settings.pauses_ms, settings.idle_minutes * 60,
                    on_error=lambda error: reader_holder[0].on_error(error))

    table = PronunciationTable(paths.pronunciations_file(), tray.notify)
    window = PronunciationWindow(
        lambda: Screen(paths.pronunciations_file(), builtin_pronunciations(), table,
                       lambda segments: reader.start(segments, settings.speed)),
        lambda: open_pronunciations(paths.pronunciations_file(), tray.notify))  # when the window cannot be made
    app = App(settings, reader, bound_capture(settings, settings.hotkey), table, tray.notify, beep,
              lambda captured, segments: write_last_reading(paths.last_reading_file(), captured, segments),
              lambda current, name: save_setting(config_path, current, name),
              capture_word=bound_capture(settings, settings.pronunciation_hotkey),
              open_pronunciations=window.show)
    reader_holder.append(app)
    tray.set_menu(lambda: menu_entries(
        settings, engine_voices(engine), startup_enabled(startup.enabled),
        app.set_speed, app.set_voice,
        window.show,
        lambda: open_last_reading(paths.last_reading_file(), tray.notify),
        lambda: startup.set_enabled(not startup_enabled(startup.enabled)),
        tray.stop,
    ))

    reader.warm_up()
    listeners = start_shortcuts(settings, HotkeyListener, tray.notify, app.on_hotkey, app.on_pronunciation_hotkey,
                                app.on_pause_hotkey)

    def stop() -> None:
        window.stop()
        for listener in listeners:
            listener.stop()
        reader.shutdown()

    return stop


def engine_voices(engine) -> list[str]:
    try:
        return engine.voices()
    except Exception:
        _log.warning("the voices could not be listed", exc_info=True)
        return []

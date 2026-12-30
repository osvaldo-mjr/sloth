"""The wiring of the program and the decision a press of each shortcut takes: for the reading's, stop, or capture,
prepare and read; for the pronunciation shortcut's, capture the selected word and open the pronunciations window on
it; for the pause shortcut's, pause the reading or go on with it. Also the change of the voice that reads, which no
press falls in the middle of."""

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
from sloth.config import CHATTERBOX, KOKORO, Settings
from sloth.speech import prepare
from sloth.speech.pronounce import builtin_pronunciations, merge_pronunciations, parse_pronunciations
from sloth.speech.segments import Segment
from sloth.voice import choice
from sloth.voice.engine import SAMPLE_RATE, Engine, ModelMissing, is_card_failure
from sloth.voice.voices import ENGLISH_INITIALS, PORTUGUESE_INITIALS
from sloth.voice.worker_engine import WorkerFailed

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
    if isinstance(error, WorkerFailed):
        return texts.CHATTERBOX_FAILED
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
                player.drain()  # the stream is stopped, which waits for the tone to be heard, and closed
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
        engine: str = KOKORO,  # the name of the engine the reader was given
        make_engine: Callable[[str], Engine] = choice.make_engine,
        installed: Callable[[], bool] = choice.chatterbox_installed,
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
        self.engine = engine  # the one in use: not the setting's when that one is not installed
        self._make_engine = make_engine
        self._installed = installed
        # One press of any shortcut is decided at a time, from the stop to the start, and so is a change of voice.
        self._press = threading.Lock()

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
                segments = prepare(captured.html, captured.text, self._pronunciations(),
                                   english=choice.detects_english(self.engine, self.settings))
                segments = choice.adapted(self.engine, segments, self.settings)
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
            self._say_when_loading()
            self._reader.start(segments, self.settings.speed)

    def try_out(self, segments: Sequence[Segment]) -> None:
        """Says a word from the pronunciations window beside the reading, which keeps its place."""
        with self._press:
            self._say_when_loading()
            self._reader.try_out(choice.adapted(self.engine, list(segments), self.settings), self.settings.speed)

    def _say_when_loading(self) -> None:
        """Said before something is read with a voice that takes long to load and is not ready."""
        if self.engine == CHATTERBOX and not self._reader.engine_loaded:
            self._say(texts.CHATTERBOX_LOADING)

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
                self._say_when_loading()  # a reading left paused for the idle time gave the voice up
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
        """`voice`, one of Kokoro's, reads Portuguese from the next reading, with Kokoro whatever read before."""
        with self._press:
            self.settings.voice = voice
            self._use(KOKORO)
            self._reader.set_voices(choice.reading_voices(self.engine, self.settings))
            self._persist("voice")

    def set_engine(self, name: str) -> None:
        """The engine `name` reads from now on. The change stops the reading, and the new engine loads in the
        background."""
        with self._press:
            if name == CHATTERBOX != self.engine and not self._installed():  # removed since the menu was built
                self._say(texts.CHATTERBOX_NOT_INSTALLED)
                return
            self._use(name)

    def _use(self, name: str) -> None:
        """With the press held."""
        if self.engine != name:
            self._reader.set_engine(self._make_engine(name), choice.idle_seconds(name, self.settings))
            self.engine = name
            self._reader.set_voices(choice.reading_voices(name, self.settings))
            self._reader.warm_up()
            if name == CHATTERBOX:
                self._say(texts.CHATTERBOX_CHOSEN)
        if self.settings.engine != name:
            self.settings.engine = name
            self._persist("engine")

    def set_english_voice(self, voice: str) -> None:
        """`voice` reads English from the next reading; "" reads everything with the Portuguese voice."""
        self.settings.english_voice = voice
        self._reader.set_voices(choice.reading_voices(self.engine, self.settings))
        self._persist("english_voice")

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


def capture_for(settings: Settings, name: str, capture=None, send_copy=None,
                held_keys=None) -> Callable[[], Captured | None]:
    """The capture a press of the shortcut of the setting `name` runs, made at each press with `bound_capture` from
    the combination the setting holds then: a shortcut changed in the shortcuts window waits for its new keys."""
    return lambda: bound_capture(settings, getattr(settings, name), capture, send_copy, held_keys)()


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
    from sloth.win import identity, instance

    if not instance.acquire(paths.instance_name()):
        _log.info("another copy of Sloth is already running; this one ends")
        return 0
    if not identity.adopt():  # before the tray icon: its notices take the name the process has by then
        _log.warning("Windows did not take the name Sloth for this process; its notices will say Python")
    tray = Tray()
    return run(tray, lambda: _start(tray))


def _start(tray) -> Callable[[], None]:
    """Everything between the tray and its loop: settings, voice, reader, the pronunciations and shortcuts windows,
    menu and the shortcuts. Returns what stops them."""
    from sloth.capture import capture_selection
    from sloth.config import load_settings, save_setting, write_defaults
    from sloth.last_copy import LastCopy
    from sloth.last_reading import drop_if_not_kept, write_last_reading
    from sloth.pronunciation_screen import Screen
    from sloth.pronunciation_window import Window
    from sloth.shortcuts import Shortcuts
    from sloth.shortcuts_screen import ShortcutsScreen
    from sloth.shortcuts_window import ShortcutsWindow
    from sloth.tray import menu_entries, open_last_reading, open_pronunciations, open_settings
    from sloth.voice.player import Player
    from sloth.voice.reader import Reader
    from sloth.win import clipboard, startup
    from sloth.win.keys import HotkeyListener
    from sloth.win.power import never_throttle
    from sloth.window_thread import WindowThread

    never_throttle()
    config_path = paths.config_file()
    try:
        write_defaults(config_path)  # the first time, so a person who edits it finds every key there
    except OSError:
        _log.warning("the settings file could not be written", exc_info=True)
    settings, unusable = load_settings(config_path)
    if unusable:
        tray.notify(texts.SETTINGS_RESET)
    try:
        drop_if_not_kept(paths.last_reading_file(), settings.keep_last_reading)
    except OSError:
        _log.warning("the old last reading could not be deleted", exc_info=True)

    kokoro = choice.make_engine(KOKORO)  # kept while Chatterbox reads too: the menu lists its voices
    engine = choice.engine_at_start(settings)
    if engine != settings.engine:
        tray.notify(texts.CHATTERBOX_NOT_INSTALLED)

    def make_engine(name: str) -> Engine:
        return kokoro if name == KOKORO else choice.make_engine(name)

    beep = ShortTone(Player)  # its own player each time, so it never cuts or waits for a reading
    reader_holder: list[App] = []
    reader = Reader(make_engine(engine), Player(), settings.pauses_ms, choice.idle_seconds(engine, settings),
                    choice.reading_voices(engine, settings), on_error=lambda error: reader_holder[0].on_error(error))

    table = PronunciationTable(paths.pronunciations_file(), tray.notify)
    windows = WindowThread()
    show_pronunciations = windows.add(
        "pronunciations",
        lambda toplevel, scale: Window(toplevel, Screen(paths.pronunciations_file(), builtin_pronunciations(), table,
                                                        lambda segments: reader_holder[0].try_out(segments)),
                                       scale),
        lambda: open_pronunciations(paths.pronunciations_file(), tray.notify))  # when the window cannot be made
    # A program that copies the selection by itself answers nothing to the copy chord: both captures are told when
    # the clipboard was last changed, so a press right after such a copy reads it.
    last_copy = LastCopy(clipboard.sequence_number)
    last_copy.start()
    capture = functools.partial(capture_selection, last_copy=last_copy)
    app = App(settings, reader, capture_for(settings, "hotkey", capture), table, tray.notify, beep,
              lambda captured, segments: write_last_reading(paths.last_reading_file(), captured, segments),
              lambda current, name: save_setting(config_path, current, name),
              capture_word=capture_for(settings, "pronunciation_hotkey", capture),
              open_pronunciations=show_pronunciations, engine=engine, make_engine=make_engine)
    reader_holder.append(app)
    shortcuts = Shortcuts(settings, HotkeyListener, {"hotkey": app.on_hotkey,
                                                     "pronunciation_hotkey": app.on_pronunciation_hotkey,
                                                     "pause_hotkey": app.on_pause_hotkey}, tray.notify)
    show_shortcuts = windows.add(
        "shortcuts",
        lambda toplevel, scale: ShortcutsWindow(
            toplevel, ShortcutsScreen(settings, shortcuts, lambda name: save_setting(config_path, settings, name)),
            scale),
        lambda: open_settings(config_path, tray.notify))  # when the window cannot be made
    tray.set_menu(lambda: menu_entries(
        settings, engine_voices(kokoro, PORTUGUESE_INITIALS), engine_voices(kokoro, ENGLISH_INITIALS),
        app.engine, choice.chatterbox_installed(),
        startup_enabled(startup.enabled),
        app.set_speed, app.set_voice, lambda: app.set_engine(CHATTERBOX), app.set_english_voice,
        show_pronunciations,
        show_shortcuts,
        lambda: open_last_reading(paths.last_reading_file(), tray.notify),
        lambda: startup.set_enabled(not startup_enabled(startup.enabled)),
        tray.stop,
    ))

    reader.warm_up()
    shortcuts.start()

    def stop() -> None:
        windows.stop()
        shortcuts.stop()
        last_copy.stop()
        reader.shutdown()

    return stop


def engine_voices(engine, initials: str) -> list[str]:
    """The voices whose names start with one of `initials`, or none when they cannot be listed."""
    try:
        return engine.voices(initials)
    except Exception:
        _log.warning("the voices could not be listed", exc_info=True)
        return []

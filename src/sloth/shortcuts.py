"""The three shortcuts while the program runs: which they are and what each does in the window's words, started at the
start with a notice for each that cannot be, stopped while the shortcuts window waits for the keys of a new one and
started again after, and one moved to another combination without restarting the program.

The precedence is the settings' order: reading, pronunciation, pause. A setting that names the combination of one
before it is said at the start and stays off until it is changed: the earlier one keeps it.

A shortcut is a listener of `sloth.win.keys`, each on its own thread, and is never changed in place: it is stopped,
which gives the combination back to Windows, and another is started. Moving one stops the old listener before the new
one is tried, so a combination can be moved to itself, and starts the old one again when the new one is refused.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable, Mapping

from sloth import texts
from sloth.combos import shown
from sloth.config import Settings
from sloth.win.keys import HotkeyTaken, parse_combo

_log = logging.getLogger(__name__)

NAMES = ("hotkey", "pronunciation_hotkey", "pause_hotkey")  # the settings, in their order of precedence
_ACTIONS = {"hotkey": "KEYS_READING", "pronunciation_hotkey": "KEYS_PRONUNCIATION", "pause_hotkey": "KEYS_PAUSE"}


def action(name: str) -> str:
    """What the shortcut of the setting `name` does, as the shortcuts window and the notices say it."""
    return getattr(texts, _ACTIONS[name])


def start_listener(listener, notify: Callable[[str], None], hotkey: str) -> bool:
    """Starts the shortcut: True once it listens. One that cannot be had is said, never raised: the tray still works
    without it."""
    try:
        listener.start()
    except HotkeyTaken:
        _log.warning("the shortcut %s is taken by another program", hotkey)
        notify(texts.HOTKEY_TAKEN.format(hotkey=shown(hotkey)))
    except Exception:
        _log.exception("the shortcut %s could not be started", hotkey)
        notify(texts.HOTKEY_FAILED.format(hotkey=shown(hotkey)))
    else:
        return True
    return False


class Shortcuts:
    """The listeners that are on, by setting. `make_listener(combo, on_press)` makes one; `on_press` holds each
    setting's press. Called from the tray's start, the shortcuts window's thread and the program's end, one at a time."""

    def __init__(self, settings: Settings, make_listener, on_press: Mapping[str, Callable[[], None]],
                 notify: Callable[[str], None]) -> None:
        self._settings = settings
        self._make = make_listener
        self._on_press = dict(on_press)
        self._notify = notify
        self._on: dict[str, object] = {}  # the listeners that listen now
        self._suspended: set[str] | None = None  # while suspended: the shortcuts that were on before
        self._lock = threading.RLock()

    def start(self) -> None:
        """Each shortcut on, in order; one that names an earlier one's combination is said and left off."""
        with self._lock:
            kept: dict[tuple[int, int], str] = {}  # each combination so far, and the setting that has it
            for name in NAMES:
                combo = getattr(self._settings, name)
                other = kept.setdefault(parse_combo(combo), name)
                if other != name:
                    _log.warning("the shortcut %s of %s is %s's; it is not started", combo, name, other)
                    self._notify(texts.HOTKEY_SAME_AS_ANOTHER.format(hotkey=shown(combo), setting=action(name),
                                                                     other=action(other)))
                    continue
                self._begin(name, combo, self._notify)

    def suspend(self) -> None:
        """Every shortcut off, so none fires on the keys a row of the window is waiting for, and so the window gets
        those keys at all: a registered combination never reaches a window. A second call changes nothing."""
        with self._lock:
            if self._suspended is not None:
                return
            self._suspended = set(self._on)
            for listener in self._on.values():
                listener.stop()
            self._on.clear()

    def resume(self) -> None:
        """Every shortcut that is off is started again, in order, but one that names an earlier one's combination.
        One that was on before and cannot be had now is said; one that was already off is tried again quietly."""
        with self._lock:
            were_on = self._suspended if self._suspended is not None else set(self._on)
            self._suspended = None
            kept: set[tuple[int, int]] = set()
            for name in NAMES:
                combo = getattr(self._settings, name)
                parsed = parse_combo(combo)
                if parsed in kept:
                    continue
                kept.add(parsed)
                if name not in self._on:
                    self._begin(name, combo, self._notify if name in were_on else lambda message: None)

    def take(self, name: str, combo: str) -> None:
        """The shortcut of `name` moved to `combo`, listening, and the setting with it. When `combo` cannot be had the
        error is raised (HotkeyTaken when another program holds it) and the old combination listens again if it did;
        the setting is unchanged. While suspended, the moved one alone listens until `resume`."""
        with self._lock:
            old = self._on.pop(name, None)
            if old is not None:
                old.stop()
            listener = self._make(combo, self._on_press[name])
            try:
                listener.start()
            except Exception:
                if old is not None:  # a failure here is logged by start_listener; the window says the first one
                    self._begin(name, getattr(self._settings, name), lambda message: None)
                raise
            self._on[name] = listener
            setattr(self._settings, name, combo)

    def stop(self) -> None:
        with self._lock:
            for listener in self._on.values():
                listener.stop()
            self._on.clear()

    def _begin(self, name: str, combo: str, notify: Callable[[str], None]) -> None:
        listener = self._make(combo, self._on_press[name])
        if start_listener(listener, notify, combo):
            self._on[name] = listener

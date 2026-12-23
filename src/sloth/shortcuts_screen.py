"""What the shortcuts window shows and does, as plain data and functions that run without a window: its three rows,
a row waiting for the keys of a new combination, what a key pressed then does, a combination applied and saved at
once or refused with the old one kept, and the defaults put back.

Every action returns the `ShortcutsView` the window draws next, as `pronunciation_screen` does for its window;
`shortcuts_window` is the tkinter shell over this and draws only. A key press reaches here already read by
`combos.read_press`. The shortcuts themselves are `shortcuts.Shortcuts`: while a row waits every one of them is off,
so none fires on the keys being pressed and the window gets them at all, and each is on again once the row is done.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass

from sloth import texts
from sloth.combos import Kind, Press, same, shown
from sloth.config import Settings
from sloth.shortcuts import Shortcuts, action
from sloth.win.keys import HotkeyTaken

_log = logging.getLogger(__name__)

ROWS = ("hotkey", "pause_hotkey", "pronunciation_hotkey")  # the window's order: reading, pause, pronunciation


@dataclass(frozen=True)
class ShortcutRow:
    name: str  # the setting
    action: str  # what the shortcut does
    combination: str  # as people write it, or the sentence that asks for keys while the row waits
    waiting: bool


@dataclass(frozen=True)
class ShortcutsView:
    rows: tuple[ShortcutRow, ...]
    waiting: int | None  # the row waiting for keys, if one is
    status: str  # the last line


class ShortcutsScreen:
    """The window's state between two actions: the row that waits, if one does, and the last line. The combinations
    themselves are the settings', which `shortcuts` moves and `save(name)` writes, one key at a time."""

    def __init__(self, settings: Settings, shortcuts: Shortcuts, save: Callable[[str], None]) -> None:
        self._settings = settings
        self._shortcuts = shortcuts
        self._save = save
        self._waiting: int | None = None
        self._status = texts.KEYS_APPLIES

    # --- what the window asks ---

    def open(self) -> ShortcutsView:
        """The rows as the settings hold them now; a row left waiting when the window was closed is left as it was."""
        self._stop_waiting()
        self._status = texts.KEYS_APPLIES
        return self._view()

    def change(self, index: int) -> ShortcutsView:
        """The row waits for keys, with every shortcut off. Asked again on the row that waits (its button reads
        Cancel then), the row is left as it was."""
        if self._waiting == index:
            return self.cancel()
        self._stop_waiting()
        self._shortcuts.suspend()
        self._waiting = index
        self._status = texts.KEYS_WAITING_HINT
        return self._view()

    def cancel(self) -> ShortcutsView:
        """Esc, or the waiting row's button: the row as it was, and every shortcut on again."""
        if self._waiting is not None:
            self._stop_waiting()
            self._status = texts.KEYS_APPLIES
        return self._view()

    def pressed(self, press: Press) -> ShortcutsView:
        """A key pressed while a row waits. A modifier alone keeps it waiting; a key that cannot be a combination is
        said and keeps it waiting for another; a combination ends the wait, applied or refused."""
        if self._waiting is None or press.kind is Kind.MODIFIER:
            return self._view()
        if press.kind is Kind.ESCAPE:
            return self.cancel()
        if press.kind is Kind.REFUSED:
            self._status = getattr(texts, press.refusal).format(shortcut=shown(press.combo) if press.combo else "")
            return self._view()
        name = ROWS[self._waiting]
        other = next((row for row in ROWS if row != name and same(press.combo, getattr(self._settings, row))), None)
        if same(press.combo, getattr(self._settings, name)):
            self._status = texts.KEYS_APPLIES  # its own combination again: nothing to move
        elif other is not None:  # refused here, never by the registration: the other row's is off while this waits
            self._status = texts.KEYS_SAME_AS_ROW.format(shortcut=shown(press.combo), other=action(other))
        else:
            said = self._apply({name: press.combo})
            self._status = " ".join(said) or texts.KEYS_SAVED.format(shortcut=shown(press.combo))
        self._waiting = None
        self._shortcuts.resume()
        return self._view()

    def restore_defaults(self) -> ShortcutsView:
        """The three back to the values Sloth starts with, each one applied, saved or refused as a change is. Every
        shortcut is off while they move, so two that were swapped can trade places."""
        self._stop_waiting()
        defaults = Settings()
        targets = {name: getattr(defaults, name) for name in ROWS
                   if not same(getattr(self._settings, name), getattr(defaults, name))}
        said: list[str] = []
        if targets:
            self._shortcuts.suspend()
            try:
                said = self._apply(targets)
            finally:
                self._shortcuts.resume()
        self._status = " ".join(said) or texts.KEYS_RESTORED
        return self._view()

    # --- inside ---

    def _stop_waiting(self) -> None:
        if self._waiting is not None:
            self._waiting = None
            self._shortcuts.resume()

    def _apply(self, targets: dict[str, str]) -> list[str]:
        """Each setting in `targets` moved to its combination and saved, every shortcut being off; what was refused, in
        the window's order. A moved one goes back to what it was when it cannot be saved, and when it would share a
        combination with a row that kept its own because it was refused."""
        before = {name: getattr(self._settings, name) for name in targets}
        moved: set[str] = set()
        saved: set[str] = set()
        said: dict[str, str] = {}
        for name, combo in targets.items():
            try:
                self._shortcuts.take(name, combo)
            except HotkeyTaken:
                said[name] = texts.KEYS_TAKEN.format(shortcut=shown(combo))
            except Exception:
                _log.warning("the shortcut %s could not be had for %s", combo, name, exc_info=True)
                said[name] = texts.KEYS_FAILED.format(shortcut=shown(combo))
            else:
                moved.add(name)
        while True:
            self._untangle(moved, before, said)
            pending = [name for name in ROWS if name in moved and name not in saved]
            if not pending:
                break
            for name in pending:
                try:
                    self._save(name)
                except Exception:
                    _log.warning("the setting %s could not be saved", name, exc_info=True)
                    self._move_back(name, before[name])
                    moved.discard(name)
                    said[name] = texts.KEYS_UNSAVED
                else:
                    saved.add(name)
        for name in saved - moved:  # saved, then moved back by a later refusal: the file is put back too
            try:
                self._save(name)
            except Exception:
                _log.warning("the setting %s could not be saved back", name, exc_info=True)
        return [said[name] for name in ROWS if name in said]

    def _untangle(self, moved: set[str], before: dict[str, str], said: dict[str, str]) -> None:
        """A moved row that now shares its combination with another row goes back: the other kept it."""
        tangled = True
        while tangled:
            tangled = False
            for name in [row for row in ROWS if row in moved]:
                combo = getattr(self._settings, name)
                other = next((row for row in ROWS if row != name and same(combo, getattr(self._settings, row))), None)
                if other is not None:
                    self._move_back(name, before[name])
                    moved.discard(name)
                    said[name] = texts.KEYS_SAME_AS_ROW.format(shortcut=shown(combo), other=action(other))
                    tangled = True

    def _move_back(self, name: str, combo: str) -> None:
        try:
            self._shortcuts.take(name, combo)
        except Exception:
            _log.warning("the shortcut %s of %s could not be had back", combo, name, exc_info=True)

    def _view(self) -> ShortcutsView:
        rows = tuple(ShortcutRow(name, action(name),
                                 texts.KEYS_WAITING if index == self._waiting else shown(getattr(self._settings, name)),
                                 index == self._waiting)
                     for index, name in enumerate(ROWS))
        return ShortcutsView(rows, self._waiting, self._status)

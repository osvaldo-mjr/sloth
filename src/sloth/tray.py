"""The tray icon and its menu: the menu as plain data that can be tested, and pystray as the thin shell that shows it.

Also what three entries open in the editor (the pronunciations file and the settings file only when the window that
entry opens cannot be drawn), and the icon, drawn in code, which those windows wear too.
"""

from __future__ import annotations

import logging
import os
import threading
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

from sloth import texts
from sloth.config import CHATTERBOX, KOKORO, Settings

_log = logging.getLogger(__name__)
_RIGHT_BUTTON_UP = 0x0205  # the message the icon opens its menu on
SPEEDS = tuple(round(1.0 + step / 10, 1) for step in range(11))


@dataclass(frozen=True)
class MenuEntry:
    label: str
    action: Callable[[], None] | None = None
    checked: bool | None = None  # None: not a choice, so no mark; True/False: a choice, marked or not
    children: tuple["MenuEntry", ...] | None = None  # a submenu; its entries carry the actions


def speed_label(speed: float) -> str:
    return f"{speed:.1f}".replace(".", texts.DECIMAL_MARK)


def menu_entries(
    settings: Settings,
    voices: list[str],  # Kokoro's Portuguese voices
    english_voices: list[str],  # and its English ones
    engine: str,  # the engine in use, which is not the setting's when that one is not installed
    chatterbox_installed: bool,
    startup_on: bool,
    set_speed: Callable[[float], None],
    set_voice: Callable[[str], None],  # one of Kokoro's
    set_chatterbox: Callable[[], None],
    set_english_voice: Callable[[str], None],  # "" turns English reading off
    open_pronunciations: Callable[[], None],
    open_shortcuts: Callable[[], None],
    open_last_reading: Callable[[], None],
    toggle_startup: Callable[[], None],
    quit_: Callable[[], None],
) -> list[MenuEntry]:
    """The menu as it should look right now, with the marks computed from the live settings."""
    speeds = tuple(
        MenuEntry(speed_label(s), (lambda s=s: set_speed(s)), checked=abs(settings.speed - s) < 0.005) for s in SPEEDS
    )
    names = tuple(MenuEntry(v, (lambda v=v: set_voice(v)), checked=engine == KOKORO and v == settings.voice)
                  for v in voices)
    if chatterbox_installed:
        names += (MenuEntry(texts.MENU_CHATTERBOX, set_chatterbox, checked=engine == CHATTERBOX),)
    english = (MenuEntry(texts.MENU_NO_ENGLISH_VOICE, lambda: set_english_voice(""),
                         checked=settings.english_voice == ""),
               *(MenuEntry(v, (lambda v=v: set_english_voice(v)), checked=v == settings.english_voice)
                 for v in english_voices))
    if engine == CHATTERBOX:
        english = (MenuEntry(texts.MENU_CHATTERBOX_READS_ENGLISH),)
    return [
        MenuEntry(texts.MENU_SPEED, children=speeds),
        MenuEntry(texts.MENU_VOICE, children=names or (MenuEntry(texts.MENU_NO_VOICES),)),
        MenuEntry(texts.MENU_ENGLISH_VOICE, children=english),
        MenuEntry(texts.MENU_PRONUNCIATIONS, open_pronunciations),
        MenuEntry(texts.MENU_SHORTCUTS, open_shortcuts),
        MenuEntry(texts.MENU_LAST_READING, open_last_reading),
        MenuEntry(texts.MENU_STARTUP, toggle_startup, checked=startup_on),
        MenuEntry(texts.MENU_QUIT, quit_),
    ]


def open_pronunciations(path: Path, notify: Callable[[str], None], opener: Callable[[str], None] | None = None) -> None:
    """Creates the owner's file with its explanation when missing, then opens it in the default editor. The menu entry
    does this only when the pronunciations window cannot be drawn."""
    opener = opener or os.startfile
    try:
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(texts.PRONUNCIATIONS_HEADER, encoding="utf-8")
        opener(str(path))
    except OSError:
        _log.warning("the pronunciation file could not be opened", exc_info=True)
        notify(texts.CANNOT_OPEN)


def open_settings(path: Path, notify: Callable[[str], None], opener: Callable[[str], None] | None = None) -> None:
    """Creates the settings file with the starting values when missing, then opens it in the default editor. The menu
    entry does this only when the shortcuts window cannot be drawn."""
    from sloth.config import write_defaults

    opener = opener or os.startfile
    try:
        write_defaults(path)
        opener(str(path))
    except OSError:
        _log.warning("the settings file could not be opened", exc_info=True)
        notify(texts.CANNOT_OPEN)


def open_last_reading(path: Path, notify: Callable[[str], None], opener: Callable[[str], None] | None = None) -> None:
    opener = opener or os.startfile
    if not path.exists():
        notify(texts.NO_LAST_READING)
        return
    try:
        opener(str(path))
    except OSError:
        _log.warning("the last reading could not be opened", exc_info=True)
        notify(texts.CANNOT_OPEN)


def draw_icon(size: int = 64):
    """A plain rounded square with an S, drawn in code."""
    from PIL import Image, ImageDraw, ImageFont

    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((2, 2, size - 3, size - 3), radius=size // 4, fill=(46, 125, 90, 255))
    try:
        font = ImageFont.truetype("arialbd.ttf", int(size * 0.62))
    except OSError:
        font = ImageFont.load_default(int(size * 0.62))
    draw.text((size / 2, size / 2), "S", fill=(255, 255, 255, 255), font=font, anchor="mm")
    return image


def pystray_items(entries: Sequence[MenuEntry]) -> Iterator:
    """The entries as the tray library's own. A submenu always opens, even when its one line cannot be pressed: that
    line is there to be read."""
    import pystray

    for entry in entries:
        if entry.children is not None:
            yield pystray.MenuItem(entry.label, pystray.Menu(lambda e=entry: pystray_items(e.children)))
        else:
            yield pystray.MenuItem(entry.label, _runner(entry.action),
                                   checked=(lambda item, e=entry: e.checked) if entry.checked is not None else None,
                                   enabled=entry.action is not None)


def _runner(action: Callable[[], None] | None):
    def run(icon=None, item=None) -> None:
        if action is None:
            return
        try:
            action()
        except Exception:
            _log.exception("a menu action failed")

    return run


def refreshed_when_opened(icon_class):
    """The library's icon with its menu built again when it is about to open. By itself the library builds it at the
    start and after each choice, so what changed in between (a voice just installed) would not be there."""

    class Refreshed(icon_class):
        def _on_notify(self, wparam, lparam):
            if lparam == _RIGHT_BUTTON_UP:
                try:
                    self.update_menu()
                except Exception:
                    _log.warning("the menu could not be built again", exc_info=True)
            return super()._on_notify(wparam, lparam)

    return Refreshed


class Tray:
    """The icon on the main thread. Notices raised before it is up are kept and shown once it is."""

    def __init__(self) -> None:
        self._menu_source: Callable[[], list[MenuEntry]] = lambda: []
        self._icon = None
        self._lock = threading.Lock()
        self._waiting: list[str] = []

    def set_menu(self, source: Callable[[], list[MenuEntry]]) -> None:
        self._menu_source = source

    def notify(self, message: str) -> None:
        with self._lock:
            if self._icon is None:
                self._waiting.append(message)
                return
            icon = self._icon
        try:
            icon.notify(message, texts.TITLE)
        except Exception:
            _log.warning("a notice could not be shown", exc_info=True)

    def stop(self) -> None:
        with self._lock:
            icon = self._icon
        if icon is not None:
            icon.stop()

    def run(self) -> None:
        import pystray

        menu = pystray.Menu(lambda: pystray_items(self._menu_source()))
        icon = refreshed_when_opened(pystray.Icon)("Sloth", draw_icon(), texts.TITLE, menu)

        def ready(icon) -> None:
            icon.visible = True
            with self._lock:
                self._icon = icon
                waiting, self._waiting = self._waiting, []
            for message in waiting:
                self.notify(message)

        icon.run(setup=ready)

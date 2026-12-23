"""What the pronunciations window shows and does, as plain data and functions that run without a window: its rows,
what choosing one puts in the fields, what it shows when it is opened on a word, when Remove applies, what Save and
Remove do to the owner's file, to the rows and to the fields, and what each hear button hands to the voice.

Every action takes what the two fields hold and returns the `View` the window draws next, the way `tray.menu_entries`
is the menu and pystray only shows it. `pronunciation_window` is the tkinter shell over this; nothing here draws.
"""

from __future__ import annotations

import logging
import unicodedata
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from sloth import texts
from sloth.pronunciation_file import NotAllowed, Problem, Unreadable, problem, read_table, remove_word, set_word
from sloth.speech import prepare
from sloth.speech.pronounce import word_key
from sloth.speech.segments import Pause, Segment

_log = logging.getLogger(__name__)

_PROBLEM_TEXT = {
    Problem.WORD_EMPTY: "PRON_WORD_EMPTY",
    Problem.WORD_EQUALS: "PRON_WORD_EQUALS",
    Problem.WORD_HASH: "PRON_WORD_HASH",
    Problem.WORD_LINE_BREAK: "PRON_LINE_BREAK",
    Problem.SPELLING_EMPTY: "PRON_SPELLING_EMPTY",
    Problem.SPELLING_LINE_BREAK: "PRON_LINE_BREAK",
}


@dataclass(frozen=True)
class Row:
    written: str
    spoken: str
    yours: bool  # the owner's line, or one that ships

    @property
    def source(self) -> str:
        return texts.PRON_YOURS if self.yours else texts.PRON_SHIPPED


@dataclass(frozen=True)
class View:
    rows: tuple[Row, ...]
    selected: int | None  # the row of the word in the left field, when it is listed
    word: str  # what the left field holds
    spelling: str  # what the right field holds
    status: str  # the last line
    removable: bool  # whether Remove applies to the left field


def _alphabetical(word: str) -> tuple[str, str]:
    """Without regard to capitals or accents; the word itself only to settle a tie."""
    plain = "".join(c for c in unicodedata.normalize("NFKD", word.casefold()) if not unicodedata.combining(c))
    return plain, word


def rows_of(owner: Mapping[str, str], shipped: Mapping[str, str]) -> list[Row]:
    """The owner's words, then the shipped ones he has not replaced, each group alphabetical."""
    replaced = {word_key(word) for word in owner}
    yours = [Row(word, spoken, True) for word, spoken in owner.items()]
    ships = [Row(word, spoken, False) for word, spoken in shipped.items() if word_key(word) not in replaced]
    return sorted(yours, key=lambda row: _alphabetical(row.written)) + \
        sorted(ships, key=lambda row: _alphabetical(row.written))


class Screen:
    """The window's state between two actions: the rows as last read from the file, and the last line."""

    def __init__(
        self,
        path: Path,
        shipped: Mapping[str, str],
        table: Callable[[], Mapping[str, str]],  # the table a reading uses now, saved file and all
        speak: Callable[[Sequence[Segment]], None],  # hands segments to the voice; never waits for them
    ) -> None:
        self._path = path
        self._shipped = dict(shipped)
        self._table = table
        self._speak = speak
        self._owner: dict[str, str] = {}
        self._rows: tuple[Row, ...] = ()
        self._status = ""

    # --- what the window asks ---

    def open(self, word: str = "", spelling: str = "") -> View:
        """The rows read afresh from disk, and the fields as they were."""
        self._status = texts.PRON_APPLIES if self._reload() else texts.PRON_UNREADABLE
        return self._view(word, spelling)

    def open_on(self, word: str) -> View:
        """The rows read afresh from disk, opened on `word` (the pronunciation shortcut's selection): the word in the
        left field and, in the right one, the spelling the table has for it (the owner's or a shipped one, matched as
        the table matches) or nothing when it has none.

        A selection all in capitals that a reading says with a line of other capitals (`GITHUB`, said with `GitHub`)
        opens on that line, written as the line is: the person came to fix what they heard, and saving it as typed
        would add a `GITHUB` line and leave the one every other capitalisation uses as it was."""
        self._status = texts.PRON_APPLIES if self._reload() else texts.PRON_UNREADABLE
        index = self._index_of(word)
        if index is None:
            folded = word.strip().casefold()
            index = next((at for at, row in enumerate(self._rows)
                          if folded and not row.written.isupper() and row.written.casefold() == folded), None)
            if index is not None:
                word = self._rows[index].written
        return self._view(word, "" if index is None else self._rows[index].spoken)

    def choose(self, index: int) -> View:
        row = self._rows[index]
        self._status = texts.PRON_APPLIES
        return self._view(row.written, row.spoken)

    def typed(self, word: str, spelling: str) -> View:
        return self._view(word, spelling)

    def save(self, word: str, spelling: str) -> View:
        found = problem(word, spelling)
        if found is not None:
            return self._said(_PROBLEM_TEXT[found], word, spelling)
        try:
            set_word(self._path, word, spelling)
        except NotAllowed as refused:
            return self._said(_PROBLEM_TEXT[refused.problem], word, spelling)
        except Unreadable:
            _log.warning("the pronunciation file could not be read, so it was not written", exc_info=True)
            return self._said("PRON_UNREADABLE", word, spelling)
        except OSError:
            _log.warning("the pronunciation file could not be written", exc_info=True)
            return self._said("PRON_UNWRITABLE", word, spelling)
        # Both fields empty and no row selected: with the pair still in them the window read as "not saved yet". The
        # last line says what was kept, and the list, read again, holds it.
        readable = self._reload()
        self._status = texts.PRON_SAVED.format(word=word.strip()) if readable else texts.PRON_UNREADABLE
        return self._view("", "")

    def remove(self, word: str, spelling: str) -> View:
        if not self._removable(word):
            return self._view(word, spelling)
        try:
            remove_word(self._path, word)
        except Unreadable:
            _log.warning("the pronunciation file could not be read, so it was not written", exc_info=True)
            return self._said("PRON_UNREADABLE", word, spelling)
        except OSError:
            _log.warning("the pronunciation file could not be written", exc_info=True)
            return self._said("PRON_UNWRITABLE", word, spelling)
        self._status = texts.PRON_APPLIES if self._reload() else texts.PRON_UNREADABLE
        index = self._index_of(word)
        if index is not None:  # the word also ships: its spelling is back
            row = self._rows[index]
            return self._view(row.written, row.spoken)
        return self._view(word, spelling)

    def hear_today(self, word: str, spelling: str) -> View:
        """The word as a reading of Portuguese would say it now: the segments `prepare` makes of it with the saved table.
        Portuguese even when the words are English, because the table it is there to try is read by the Portuguese
        voice alone."""
        if not word.strip():
            return self._said("PRON_WORD_EMPTY", word, spelling)
        segments = prepare(None, word, self._table(), english=False)
        if not segments:
            return self._said("PRON_NOTHING_TO_SAY", word, spelling)
        return self._heard(segments, word, spelling)

    def hear_this_way(self, word: str, spelling: str) -> View:
        """The right field as it is typed, in one segment with the pause of a text's end."""
        if not spelling.strip():
            return self._said("PRON_SPELLING_EMPTY", word, spelling)
        return self._heard([Segment(spelling, Pause.END)], word, spelling)

    # --- inside ---

    def _reload(self) -> bool:
        """Whether the file could be read; when not, the rows are the shipped words alone."""
        try:
            self._owner = read_table(self._path)
            readable = True
        except Unreadable:
            _log.warning("the pronunciation file could not be read", exc_info=True)
            self._owner, readable = {}, False
        self._rows = tuple(rows_of(self._owner, self._shipped))
        return readable

    def _index_of(self, word: str) -> int | None:
        key = word_key(word.strip())
        return next((index for index, row in enumerate(self._rows) if word_key(row.written) == key), None) \
            if key else None

    def _removable(self, word: str) -> bool:
        if problem(word) is not None:
            return False
        key = word_key(word.strip())
        return any(word_key(written) == key for written in self._owner)

    def _heard(self, segments: Sequence[Segment], word: str, spelling: str) -> View:
        try:
            self._speak(list(segments))
        except Exception:
            _log.warning("the window could not hand the voice what to say", exc_info=True)
            return self._said("READING_FAILED", word, spelling)
        self._status = texts.PRON_APPLIES
        return self._view(word, spelling)

    def _said(self, name: str, word: str, spelling: str) -> View:
        self._status = getattr(texts, name)
        return self._view(word, spelling)

    def _view(self, word: str, spelling: str) -> View:
        return View(self._rows, self._index_of(word), word, spelling, self._status, self._removable(word))

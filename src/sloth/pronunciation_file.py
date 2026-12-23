"""Edits the owner's pronunciation file, `%APPDATA%\\Sloth\\pronuncias.txt`, one word at a time, for the window that
teaches a pronunciation.

The file is a person's as much as the program's: it may have been written in an editor, with comments, blank lines and
lines that mean nothing to the table. So a change touches the lines of one word and no other: every other line is
written back byte for byte, in its place. "The same word" is `word_key`'s, the table's own rule. A file that exists
and cannot be read is never written over, and a write goes through a temporary file and a replace, so a crash leaves
the old file or the new one and never half of one.

The reading for a reading is `app.PronunciationTable`'s; this module only reads to change, and to list.
"""

from __future__ import annotations

import os
import tempfile
from enum import Enum
from pathlib import Path

from sloth import texts
from sloth.speech.pronounce import parse_pronunciations, word_key


class Problem(Enum):
    WORD_EMPTY = "word empty"
    WORD_EQUALS = "word has ="
    WORD_HASH = "word starts with #"
    WORD_LINE_BREAK = "word has a line break"
    SPELLING_EMPTY = "spelling empty"
    SPELLING_LINE_BREAK = "spelling has a line break"


class NotAllowed(ValueError):
    """A word or a spelling the file cannot hold as one line of the table."""

    def __init__(self, problem: Problem) -> None:
        super().__init__(problem.value)
        self.problem = problem


class Unreadable(Exception):
    """The file is there and could not be read, so it is not changed."""


def _has_line_break(text: str) -> bool:
    return len(text.splitlines()) > 1


def problem(word: str, spelling: str | None = None) -> Problem | None:
    """What keeps the pair from being one line, both sides taken without the spaces around them; the word alone when
    no spelling is given."""
    word = word.strip()
    if not word:
        return Problem.WORD_EMPTY
    if _has_line_break(word):
        return Problem.WORD_LINE_BREAK
    if "=" in word:
        return Problem.WORD_EQUALS
    if word.startswith("#"):
        return Problem.WORD_HASH
    if spelling is None:
        return None
    spelling = spelling.strip()
    if not spelling:
        return Problem.SPELLING_EMPTY
    if _has_line_break(spelling):
        return Problem.SPELLING_LINE_BREAK
    return None


def _read(path: Path) -> str | None:
    """The file as text, or None when it does not exist."""
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        return None
    except OSError as error:
        raise Unreadable(str(path)) from error
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise Unreadable(str(path)) from error


def read_table(path: Path) -> dict[str, str]:
    """The owner's words as the table reads them; empty when there is no file."""
    text = _read(path)
    return {} if text is None else parse_pronunciations(text)


def _is_line_of(line: str, key: str) -> bool:
    content = line.strip()
    if not content or content.startswith("#") or "=" not in content:
        return False
    written = content.split("=", 1)[0].strip()
    return bool(written) and word_key(written) == key


def _ending(line: str) -> str:
    return line[len(line.rstrip("\r\n")):]


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(text.encode("utf-8"))
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def set_word(path: Path, word: str, spelling: str) -> None:
    """Writes `word = spelling`: in place of the word's first line when it has one, whose repeats go; otherwise at the
    end. A missing file is created with its explanation first."""
    found = problem(word, spelling)
    if found is not None:
        raise NotAllowed(found)
    word, spelling = word.strip(), spelling.strip()
    text = _read(path)
    if text is None:
        text = texts.PRONUNCIATIONS_HEADER
    lines = text.splitlines(keepends=True)
    newline = next((_ending(line) for line in lines if _ending(line) in ("\r\n", "\n")), "\n")
    key = word_key(word)
    kept: list[str] = []
    placed = False
    for line in lines:
        if not _is_line_of(line, key):
            kept.append(line)
        elif not placed:
            kept.append(f"{word} = {spelling}{_ending(line) or newline}")
            placed = True
    if not placed:
        if kept and not _ending(kept[-1]):
            kept[-1] += newline
        kept.append(f"{word} = {spelling}{newline}")
    _write(path, "".join(kept))


def remove_word(path: Path, word: str) -> bool:
    """Takes away every line of the word. Whether there was one; a file without it is left as it is."""
    text = _read(path)
    if text is None:
        return False
    key = word_key(word.strip())
    lines = text.splitlines(keepends=True)
    kept = [line for line in lines if not _is_line_of(line, key)]
    if len(kept) == len(lines):
        return False
    _write(path, "".join(kept))
    return True

"""Owns the pronunciation table: reads `written = spoken` lines, says when two written forms are the same word, and says
each written word the way the table spells it.

The capitals rule is the table's: a written form all in capitals (`str.isupper()`) matches only as written, so the
acronym `SE` never takes the conjunction `se`; any other matches in any capitalisation, so `GitHub` covers `Github`,
`github` and `GITHUB`. `word_key` is that rule as one notion of "the same word", and every place that replaces one
line by another goes through it. A word is also said in its plural, with an `s` after it, without a line of its own.
"""

import re
from collections.abc import Iterable, Mapping
from importlib.resources import files


def word_key(written: str) -> str:
    """What two written forms share when they are the same word: the form itself when it is all in capitals, its
    casefold otherwise."""
    return written if written.isupper() else written.casefold()


def merge_pronunciations(*tables: Mapping[str, str]) -> dict[str, str]:
    """The tables one over the other: a later word replaces the same word (by `word_key`) of an earlier table, and
    keeps the written form it has in the later one."""
    merged: dict[str, str] = {}
    written_for: dict[str, str] = {}  # key -> the written form `merged` holds it under
    for table in tables:
        for written, spoken in table.items():
            key = word_key(written)
            previous = written_for.get(key)
            if previous is not None:
                del merged[previous]
            written_for[key] = written
            merged[written] = spoken
    return merged


def parse_pronunciations(source: str) -> dict[str, str]:
    """One `written = spoken` per line; `#` comments, blank lines and lines without `=` are ignored; a later line of the
    same word wins."""
    return merge_pronunciations(*({written: spoken} for written, spoken in _pairs(source.splitlines())))


def _pairs(lines: Iterable[str]) -> Iterable[tuple[str, str]]:
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        written, spoken = (side.strip() for side in line.split("=", 1))
        if written and spoken:
            yield written, spoken


def _has_plural(written: str, spoken: str) -> bool:
    """A word is also found with an `s` after it when its spoken form ends in a letter, so there is something to add
    the `s` to, and the written form does not already end in one."""
    return bool(spoken) and spoken[-1].isalpha() and written[-1] not in "sS"


def apply_pronunciations(text: str, table: Mapping[str, str]) -> str:
    """Whole words only (no letter, digit or underscore on either side), longest written form first, capitals as
    `word_key` says. A word found exactly as written is that line's; otherwise the line it folds to.

    A word is also found with an `s` right after it and is then said as its spoken form followed by `s`:
    `application = apliqueichon` reads `applications` as `apliqueichons`. A line for the plural itself wins, because
    it is tried first among written forms of the same length; and a written form all in capitals keeps its rule, so
    `API` is found in `APIs` and not in `apis` or `APIS`. Only an `s` is added: any other plural is a line."""
    if not table:
        return text
    folded = {word.casefold(): spoken for word, spoken in table.items() if not word.isupper()}
    plurals = {word for word, spoken in table.items() if _has_plural(word, spoken)}
    plural_folded = {word.casefold() for word in plurals if not word.isupper()}
    forms = [(word, False) for word in table] + [(word, True) for word in plurals]
    forms.sort(key=lambda form: (-(len(form[0]) + form[1]), form[1]))  # the plural itself, a line, is tried first
    alternatives = "|".join(
        (re.escape(word) if word.isupper() else f"(?i:{re.escape(word)})") + ("s" if plural and word.isupper()
                                                                               else "(?i:s)" if plural else "")
        for word, plural in forms)

    def spoken(match: re.Match) -> str:
        found = match.group(0)
        if found in table:
            return table[found]
        if found.casefold() in folded:
            return folded[found.casefold()]
        stem = found[:-1]
        if stem in plurals:
            return table[stem] + "s"
        return folded[stem.casefold()] + "s" if stem.casefold() in plural_folded else found

    return re.sub(rf"(?<!\w)(?:{alternatives})(?!\w)", spoken, text)


def builtin_pronunciations() -> dict[str, str]:
    """The table that ships with the program, `data/pronuncias.txt`."""
    return parse_pronunciations(files("sloth").joinpath("data", "pronuncias.txt").read_text(encoding="utf-8"))

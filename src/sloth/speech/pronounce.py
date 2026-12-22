"""Owns the pronunciation table: reads `written = spoken` lines and says each written word the way the table spells it."""

import re
from collections.abc import Mapping
from importlib.resources import files


def parse_pronunciations(source: str) -> dict[str, str]:
    """One `written = spoken` per line; `#` comments, blank lines and lines without `=` are ignored; a later line wins."""
    table: dict[str, str] = {}
    for line in source.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        written, spoken = (side.strip() for side in line.split("=", 1))
        if written and spoken:
            table[written] = spoken
    return table


def apply_pronunciations(text: str, table: Mapping[str, str]) -> str:
    """Whole words only (no letter, digit or underscore on either side), case-sensitive, longest written form first."""
    if not table:
        return text
    written = "|".join(re.escape(word) for word in sorted(table, key=len, reverse=True))
    return re.sub(rf"(?<!\w)(?:{written})(?!\w)", lambda m: table[m.group(0)], text)


def builtin_pronunciations() -> dict[str, str]:
    """The table that ships with the program, `data/pronuncias.txt`."""
    return parse_pronunciations(files("sloth").joinpath("data", "pronuncias.txt").read_text(encoding="utf-8"))

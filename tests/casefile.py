"""Reads one case of the notebook in tests/cases: a copy as it arrives, and the segments a listener should hear from it.

A case file is comment lines starting with `#`, then `== html` or `== text` and the raw input, then `== spoken` and
one segment per line as `<text> >> <pause name>`, or `<text> >> <pause name> en` for a segment read in English. The
input keeps its line breaks exactly; the newline that ends the input section is not part of it.
"""

from dataclasses import dataclass
from pathlib import Path

from sloth.speech.segments import Pause, Segment

_SPOKEN_MARK = " >> "


@dataclass(frozen=True)
class Case:
    name: str
    html: str | None
    text: str | None
    spoken: list[Segment]


def parse_spoken_line(line: str) -> Segment:
    """`<text> >> <pause name>`, with ` en` after the pause for an English segment, split at the last ` >> ` so the
    text may itself hold one."""
    text, mark, after = line.rpartition(_SPOKEN_MARK)
    words = after.split()
    if not mark or not text.strip() or len(words) not in (1, 2) or words[1:] not in ([], ["en"]):
        raise ValueError(f"not a spoken line, expected '<text> >> <pause name>' or '... en': {line!r}")
    return Segment(text.strip(), Pause(words[0]), "en" if words[1:] else "pt")


def load_case(path: Path | str) -> Case:
    path = Path(path)
    lines = path.read_text(encoding="utf-8").split("\n")
    while lines and lines[0].startswith("#"):
        lines.pop(0)
    if not lines or lines[0] not in ("== html", "== text"):
        raise ValueError(f"{path.name}: after the comments, expected '== html' or '== text', found {lines[:1]}")
    if "== spoken" not in lines:
        raise ValueError(f"{path.name}: no '== spoken' section")
    kind, spoken_at = lines[0][3:], lines.index("== spoken")
    raw = "\n".join(lines[1:spoken_at])
    spoken = [parse_spoken_line(line) for line in lines[spoken_at + 1:] if line.strip()]
    return Case(path.stem, raw if kind == "html" else None, raw if kind == "text" else None, spoken)

"""The vocabulary between the readers and the speech pipeline: a copy, whatever it came from, becomes a list of Blocks."""

from dataclasses import dataclass
from enum import StrEnum


class Kind(StrEnum):
    HEADING = "heading"
    PARAGRAPH = "paragraph"
    ITEM = "item"
    CODE = "code"
    ROW = "row"


@dataclass(frozen=True, slots=True)
class Block:
    kind: Kind
    text: str = ""  # plain text. In PARAGRAPH and ITEM a "\n" is a real line break
    level: int = 0  # HEADING: 1 to 6. ITEM: nesting depth, 0 for the outer list
    number: int | None = None  # ITEM of an ordered list: the number shown
    cells: tuple[str, ...] = ()  # ROW: one string per cell

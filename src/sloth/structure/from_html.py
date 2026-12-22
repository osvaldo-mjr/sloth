"""Reads the HTML a browser puts on the clipboard (the Windows `HTML Format` payload or a bare fragment) into Blocks."""

import re
from html.parser import HTMLParser

from sloth.blocks import Block, Kind

_HEADINGS = {f"h{n}": n for n in range(1, 7)}
# The block elements: each one ends the paragraph in progress and starts its own (inside an item or a cell, a line).
_TEXT_BLOCKS = {"p", "div", "blockquote", "section", "article", "header", "footer", "main", "aside", "nav", "dl", "dt",
                "dd", "figure", "figcaption", "address", "details", "summary", "form", "fieldset"}
_ENDS_AN_IMPLIED_LIST = {"pre", "ul", "ol", "table", "tr", *_HEADINGS, *_TEXT_BLOCKS}
_DROPPED = {"script", "style", "svg", "template", "button"}
_BREAK = object()  # a line break inside the block being collected


def blocks_from_html(html: bytes | str) -> list[Block]:
    parser = _Reader()
    parser.feed(_fragment(html))
    parser.close()
    parser.flush()
    return parser.blocks


def _fragment(html: bytes | str) -> str:
    if isinstance(html, bytes):
        header = html[:600].decode("ascii", errors="ignore")
        if header.startswith("Version:"):
            start = re.search(r"StartFragment:(\d+)", header)
            end = re.search(r"EndFragment:(\d+)", header)
            if start and end and int(start.group(1)) <= int(end.group(1)) <= len(html):
                return html[int(start.group(1)):int(end.group(1))].decode("utf-8", errors="replace")
            # Offsets that cannot be used: the header (Version:0.9, StartHTML:...) is still not text to read. It is
            # plain `Key:value` lines, so it ends where the first tag begins.
            first_tag = html.find(b"<")
            html = html[first_tag:] if first_tag != -1 else b""
        html = html.decode("utf-8", errors="replace")
    start = html.find("<!--StartFragment-->")
    end = html.find("<!--EndFragment-->")
    if start != -1 and end > start:
        return html[start + len("<!--StartFragment-->"):end]
    return html


class _Reader(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.blocks: list[Block] = []
        self._ignored: str | None = None  # the dropped element we are inside, and its depth
        self._ignored_depth = 0
        self._lists: list[list] = []  # [ordered, next number, li open, implied] per open list
        self._in_cell = False
        self._row: list[str] | None = None
        self._in_pre = False
        self._pre: list[str] = []
        self._cur: dict | None = None  # {"kind", "level", "number", "parts"}

    @property
    def _items(self) -> int:
        """Open li elements, which own the text of block elements inside them."""
        return sum(1 for entry in self._lists if entry[2])

    # -- collecting ------------------------------------------------------------------------

    def _open(self, kind: Kind, level: int = 0, number: int | None = None) -> None:
        self.flush()
        self._cur = {"kind": kind, "level": level, "number": number, "parts": []}

    def _leave_implied_list(self) -> None:
        """A list implied by items with no list around them ends with the first thing that is not one of its items."""
        if self._lists and self._lists[-1][3] and not self._lists[-1][2]:
            self._lists.pop()

    def _line_break(self) -> None:
        if self._cur and self._cur["parts"]:
            self._cur["parts"].append(_BREAK)

    @staticmethod
    def _text(parts: list) -> str:
        lines, line = [], []
        for part in parts + [_BREAK]:
            if part is _BREAK:
                lines.append(" ".join("".join(line).split()))
                line = []
            else:
                line.append(part)
        return "\n".join(text for text in lines if text)

    def flush(self) -> None:
        cur, self._cur = self._cur, None
        if cur:
            text = self._text(cur["parts"])
            if text:
                self.blocks.append(Block(cur["kind"], text, level=cur["level"], number=cur["number"]))

    # -- parser events ---------------------------------------------------------------------

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if self._ignored:
            if tag == self._ignored:
                self._ignored_depth += 1
            return
        if tag in _DROPPED:
            self._ignored, self._ignored_depth = tag, 1
            return
        if self._in_pre:
            return
        attributes = dict(attrs)
        if tag in _ENDS_AN_IMPLIED_LIST:
            self._leave_implied_list()
        if tag == "pre":
            self.flush()
            self._in_pre, self._pre = True, []
        elif tag == "br":
            self._line_break()
        elif tag in ("ul", "ol"):
            self.flush()
            start = _integer(attributes.get("start"))
            self._lists.append([tag == "ol", 1 if start is None else start, False, False])
        elif tag == "li":
            if not self._lists:  # an item copied without its list: a list of its own, at level 0
                self._lists.append([False, 1, False, True])
            ordered, following, _, _ = self._lists[-1]
            value = _integer(attributes.get("value"))
            number = (following if value is None else value) if ordered else None
            if ordered:
                self._lists[-1][1] = number + 1
            self._lists[-1][2] = True  # a li left open is closed by the next one; _open flushes it
            self._open(Kind.ITEM, level=len(self._lists) - 1, number=number)
        elif tag == "table":
            self.flush()
        elif tag == "tr":
            self.flush()
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._in_cell = True
            self._open(Kind.PARAGRAPH)
        elif tag in _HEADINGS or tag in _TEXT_BLOCKS:
            if self._items or self._in_cell:
                self._line_break()
            elif tag in _HEADINGS:
                self._open(Kind.HEADING, level=_HEADINGS[tag])
            else:
                self._open(Kind.PARAGRAPH)

    def handle_endtag(self, tag: str) -> None:
        if self._ignored:
            if tag == self._ignored:
                self._ignored_depth -= 1
                if not self._ignored_depth:
                    self._ignored = None
            return
        if self._in_pre:
            if tag == "pre":
                self._in_pre = False
                code = "".join(self._pre)
                if code.strip():
                    self.blocks.append(Block(Kind.CODE, code))
            return
        if tag in ("ul", "ol") and self._lists:
            self.flush()
            self._lists.pop()
        elif tag == "li" and self._items:
            self.flush()
            for entry in reversed(self._lists):
                if entry[2]:
                    entry[2] = False
                    break
        elif tag in ("td", "th") and self._in_cell:
            self._in_cell = False
            text = self._text(self._cur["parts"]) if self._cur else ""
            self._cur = None
            self._row.append(text)
        elif tag == "tr" and self._row is not None:
            if any(self._row):
                self.blocks.append(Block(Kind.ROW, cells=tuple(self._row)))
            self._row = None
        elif tag == "table":
            self.flush()
        elif tag in _HEADINGS or tag in _TEXT_BLOCKS:
            if not (self._items or self._in_cell):
                self.flush()

    def handle_data(self, data: str) -> None:
        if self._ignored:
            return
        if self._in_pre:
            self._pre.append(data)
            return
        if self._cur is None:
            if not data.strip():
                return
            if self._items:  # text left over after a nested list, still the outer item's
                self._open(Kind.ITEM, level=len(self._lists) - 1)
            else:
                self._open(Kind.PARAGRAPH)
        self._cur["parts"].append(data)


def _integer(value: str | None) -> int | None:
    try:
        return None if value is None else int(value)
    except ValueError:
        return None

"""Reads markdown-ish text, and what a terminal shows, into Blocks, undoing the line wrapping a terminal adds."""

import re

from sloth.blocks import Block, Kind

_FENCE = re.compile(r"^\s*(`{3,}|~{3,})[^`]*$")
_HEADING = re.compile(r"^\s*(#{1,6}) +(.*\S)\s*$")
_BULLET = re.compile(r"^(\s*)[-*+•●◦‣▪⏺] +(\S.*)$")
_NUMBERED = re.compile(r"^(\s*)(\d+)[.)] +(\S.*)$")
_QUOTE = re.compile(r"^(\s*)(?:>\s?)+")
_RULE = re.compile(r"^[\s\-:|─┼├┤┌┐└┘┬┴═+]*$")
_CELL_SPLIT = re.compile(r"[|│]")
_WRAP_MINIMUM = 40  # below this width the text is too short for a break to say anything about wrapping


def blocks_from_text(text: str) -> list[Block]:
    lines = [line.rstrip() for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    filled = [line for line in lines if line]
    if not filled:
        return []
    common = min(len(line) - len(line.lstrip()) for line in filled)
    lines = [line[common:] for line in lines]
    return _Reader(max(len(line) for line in lines)).read(lines)


class _Reader:
    def __init__(self, width: int) -> None:
        self._width = width
        self._out: list[tuple[Block, int | None]] = []  # a block and, for an item, its indentation
        self._cur: dict | None = None  # the paragraph or item still taking lines
        self._code: list[str] | None = None

    def read(self, lines: list[str]) -> list[Block]:
        for line in lines:
            self._line(line)
        self._flush()
        self._close_code()
        return self._levels()

    # -- one line --------------------------------------------------------------------------

    def _line(self, line: str) -> None:
        if self._code is not None:
            if _FENCE.match(line):
                self._close_code()
            else:
                self._code.append(line)
            return
        if not line:
            self._flush()
            return
        if _FENCE.match(line):
            self._flush()
            self._code = []
            return
        line = _QUOTE.sub(r"\1", line)
        if not line.strip() or _RULE.match(line):
            self._flush()
            return
        if len(_CELL_SPLIT.findall(line)) >= 2:
            self._flush()
            cells = [cell.strip() for cell in _CELL_SPLIT.split(line)]
            if cells and not cells[0]:
                cells.pop(0)
            if cells and not cells[-1]:
                cells.pop()
            if any(cells):
                self._out.append((Block(Kind.ROW, cells=tuple(cells)), None))
            return
        if heading := _HEADING.match(line):
            self._flush()
            self._out.append((Block(Kind.HEADING, heading.group(2), level=len(heading.group(1))), None))
            return
        if bullet := _BULLET.match(line):
            self._start(Kind.ITEM, bullet.group(2), line, len(bullet.group(1)))
        elif numbered := _NUMBERED.match(line):
            self._start(Kind.ITEM, numbered.group(3), line, len(numbered.group(1)), int(numbered.group(2)))
        else:
            indent = len(line) - len(line.lstrip())
            cur = self._cur
            if cur and (cur["kind"] is Kind.PARAGRAPH or indent > cur["indent"]):
                separator = " " if self._wrapped(cur["last"], line.strip()) else "\n"
                cur["text"] += separator + line.strip()
                cur["last"] = line
            else:
                self._start(Kind.PARAGRAPH, line.strip(), line, indent)

    def _wrapped(self, previous: str, following: str) -> bool:
        """True when the terminal, not the author, broke `previous` before `following`'s first word."""
        return self._width >= _WRAP_MINIMUM and len(previous) + 1 + len(following.split()[0]) > self._width

    # -- blocks ----------------------------------------------------------------------------

    def _start(self, kind: Kind, text: str, line: str, indent: int, number: int | None = None) -> None:
        self._flush()
        self._cur = {"kind": kind, "text": text, "last": line, "indent": indent, "number": number}

    def _flush(self) -> None:
        cur, self._cur = self._cur, None
        if cur:
            block = Block(cur["kind"], cur["text"], number=cur["number"])
            self._out.append((block, cur["indent"] if cur["kind"] is Kind.ITEM else None))

    def _close_code(self) -> None:
        code, self._code = self._code, None
        if code is not None and any(code):
            self._out.append((Block(Kind.CODE, "\n".join(code).strip("\n")), None))

    def _levels(self) -> list[Block]:
        """Gives each item its depth: its indentation, relative to the shallowest item of its run, over two."""
        blocks: list[Block] = []
        run: list[tuple[Block, int | None]] = []

        def close_run() -> None:
            if not run:
                return
            shallowest = min(indent for _, indent in run)
            previous = -1
            for block, indent in run:
                level = min((indent - shallowest) // 2, previous + 1)
                blocks.append(Block(block.kind, block.text, level=level, number=block.number))
                previous = level
            run.clear()

        for block, indent in self._out:
            if block.kind is Kind.ITEM:
                run.append((block, indent))
            else:
                close_run()
                blocks.append(block)
        close_run()
        return blocks

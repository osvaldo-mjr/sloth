"""Writes the last reading to a file in the case-file form, so a bad reading can be pasted into a case, and deletes it
when the owner no longer wants it kept."""

from __future__ import annotations

import os
from collections.abc import Sequence
from pathlib import Path

from sloth import texts
from sloth.capture import Captured
from sloth.speech.segments import Segment


def write_last_reading(path: Path, captured: Captured, segments: Sequence[Segment]) -> None:
    """Header, `== html` or `== text` with what was captured, then `== spoken` and a `text >> pause` line per segment,
    `text >> pause en` for one read in English: a Portuguese line is written as it was before English was read."""
    if captured.html is not None:
        kind, raw = "html", captured.html.decode("utf-8", errors="replace")
    else:
        kind, raw = "text", captured.text
    spoken = [f"{' '.join(segment.text.split())} >> {segment.pause.value}{' en' if segment.language == 'en' else ''}"
              for segment in segments]
    content = "\n".join([texts.LAST_READING_HEADER, f"== {kind}", raw, "== spoken", *spoken, ""])
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(content, encoding="utf-8", newline="\n")
    os.replace(temporary, path)


def drop_if_not_kept(path: Path, keep: bool) -> None:
    """At start, with `keep_last_reading` off: the file an earlier run wrote goes, since it holds text that was read."""
    if not keep:
        path.unlink(missing_ok=True)

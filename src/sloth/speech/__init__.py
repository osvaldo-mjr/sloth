"""Text preparation for the voice: `prepare` turns a copy into the segments it speaks, each followed by a named pause."""

from collections.abc import Mapping

from sloth.speech.segments import Segment, segments_from_blocks
from sloth.structure import blocks_from_html, blocks_from_text


def prepare(html: bytes | str | None, text: str, pronunciations: Mapping[str, str]) -> list[Segment]:
    """Blocks from the HTML when there is HTML and it yields at least one block, otherwise from the text."""
    blocks = blocks_from_html(html) if html is not None else []
    if not blocks:
        blocks = blocks_from_text(text)
    return segments_from_blocks(blocks, pronunciations)

"""The two readers that turn a copy into Blocks: one for the HTML a browser puts on the clipboard, one for plain text."""

from sloth.structure.from_html import blocks_from_html
from sloth.structure.from_text import blocks_from_text

__all__ = ["blocks_from_html", "blocks_from_text"]

"""Cuts the first segment of a reading short, for a voice that makes a whole segment before any of it sounds.

Only the first segment is waited for: the reader makes the ones after it while one plays. So the first sound comes as
soon as the first piece is made, and no other segment gains from being shorter.
"""

import re
from collections.abc import Sequence
from dataclasses import replace

from sloth.speech.segments import Pause, Segment

_MARK = re.compile("[,;:—] ")  # the space keeps a comma inside a number (`27,5`) from being a cut


def short_start(segments: Sequence[Segment], shortest: int = 12, whole: int = 60) -> list[Segment]:
    """`segments` with a first one longer than `whole` characters cut after its first `,` `;` `:` or `—` that has at
    least `shortest` characters before it and something after it. With no such mark the segments are as they came."""
    if not segments or len(segments[0].text) <= whole:
        return list(segments)
    first, *others = segments
    for mark in _MARK.finditer(first.text, shortest):
        rest = first.text[mark.end():].strip()
        if rest:
            return [replace(first, text=first.text[:mark.start() + 1], pause=Pause.CLAUSE),
                    replace(first, text=rest), *others]
    return [first, *others]

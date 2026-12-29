"""Cuts the segments of a reading so that, by the measured cost of a slow voice, each piece is expected to be ready
before the sound of the one before it has ended.

The voice makes a whole piece before any of it sounds, and each costs a fixed time however short it is. So a short
piece starts soon and buys little time for the next: the first is kept short, and each later one is as long as the
sound still ahead of it allows. Once the sound has run out there is a silence whatever is done, and the next piece is
as long as a first one, which buys enough to go on from; a shorter one would only bring the next silence closer.
"""

import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace

from sloth.speech.segments import Pause, Segment


@dataclass(frozen=True, slots=True)
class Cost:
    """What the voice takes, in seconds. The first two were measured on 2026-12-29 over 107 segments of real readings
    at speeds 1.3 to 1.5, on a video card shared with two other programs, and the sound per character the same day on
    three segments at 1.5. The margin is one standard deviation of the time to make a segment, 0.44 s, rounded."""

    fixed_s: float = 0.80
    per_character_s: float = 0.0234
    spoken_s_per_character: float = 0.07  # of sound, at speed 1.0
    margin_s: float = 0.4

    def to_make(self, characters: int) -> float:
        return self.fixed_s + self.margin_s + self.per_character_s * characters

    def most_made_in(self, seconds: float) -> float:
        """The most characters a piece ready within `seconds` can have."""
        spare = seconds - self.to_make(0)
        if spare < 0:
            return 0
        return spare / self.per_character_s if self.per_character_s else math.inf


_MARK = re.compile("[,;:—] ")  # the space keeps a comma inside a number (`27,5`) from being a cut
_SPACE = re.compile(r"(?<![0-9]) (?=\S)| (?=[^\s0-9])")  # with a digit on both sides it is inside a number (`12 345`)
_CONNECTIVES = {
    "pt": frozenset("e ou mas que porque para com em de do da dos das no na nos nas por como quando se".split()),
    "en": frozenset("and or but that because to with in of for as when if".split()),
}
_WORD = re.compile(r"\w+")


def paced(segments: Sequence[Segment], speed: float, pauses_ms: Mapping[Pause, int], cost: Cost = Cost(),
          first: int = 60, shortest: int = 12) -> list[Segment]:
    """`segments` cut for a reading at `speed`. The first piece has at most `first` characters, and so has one that
    the sound cannot wait for, when fewer than `shortest` would be ready in time; any other has what is ready in time.
    A segment with no place to cut (`_cut`) is left whole."""
    pieces: list[Segment] = []
    waiting = list(reversed(segments))
    ready = ends = 0.0  # when the last piece was made, and when its sound and the pause after it are over
    while waiting:
        segment = waiting.pop()
        limit = cost.most_made_in(ends - ready) if pieces else first
        if limit < shortest:
            limit = first
        if len(segment.text) > limit and (cut := _cut(segment, int(limit), shortest)):
            segment, rest = cut
            waiting.append(rest)
        pieces.append(segment)
        characters = len(segment.text)
        ready += cost.to_make(characters)
        ends = (max(ready, ends) + cost.spoken_s_per_character * characters / speed + pauses_ms[segment.pause] / 1000)
    return pieces


def _cut(segment: Segment, limit: int, shortest: int) -> tuple[Segment, Segment] | None:
    """A piece of at most `limit` characters and the rest: after the last mark, else before the last connective, else
    at the last space. A mark or a connective in the first half of `limit` is passed over, since the short piece it
    leaves would starve the next one. A piece cut at no mark is given a comma, or the voice would end it as if the
    sentence were over. The rest is no shorter than `shortest` either: a word alone costs nearly what a phrase does."""
    text = segment.text
    limit = min(limit, len(text) - shortest)
    worth = max(shortest, limit / 2)
    marks = [match.start() + 1 for match in _MARK.finditer(text, 0, limit + 1) if match.start() >= worth]
    # A space at `limit` is no place: the comma has to fit too.
    spaces = [match.start() for match in _SPACE.finditer(text) if shortest <= match.start() < limit]
    connectives = [at for at in spaces if at >= worth and _starts_with_connective(text, at + 1, segment.language)]
    for places in (marks, connectives, spaces):
        if places:
            piece, rest = text[:places[-1]], text[places[-1]:].strip()
            if piece[-1] not in ",;:—.!?…":
                piece += ","
            return replace(segment, text=piece, pause=Pause.CLAUSE), replace(segment, text=rest)
    return None


def _starts_with_connective(text: str, at: int, language: str) -> bool:
    word = _WORD.match(text, at)
    return word is not None and word[0].lower() in _CONNECTIVES[language]

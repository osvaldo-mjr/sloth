"""Decides which segments of a reading are cut for a voice that makes a whole piece before any of it sounds, and
where: few of them, and only at a mark the text already has.

Each piece costs a fixed time however short it is, and the voice ends each as it ends a phrase. So a cut buys an
earlier sound and is paid for twice: in time, and in a sentence heard in pieces. A segment therefore goes whole,
with two exceptions. A long one that opens the reading is cut once, so the first sound does not wait for all of it.
And a later one that is expected ready well after the sound before it has ended is cut at the last mark that would
be in time. With no mark of its own to cut at, a segment goes whole and the wait is accepted: nothing is cut between
two words.

This is the second rule. The first cut every segment to what was expected ready in time and added its margin to the
clock at every piece, so short pieces left less room for the next ones, for good. On 2026-12-29, in two real readings
at speed 1.5, 42 of 47 pieces had under 60 characters, while the voice had spent 68 s making 99 s of sound, and the
owner heard a phrase, a breath, a phrase. Simulated that day on twelve made-up passages with what those 47 pieces had
cost (0.78 s + 0.0186 s a character to make, 0.55 s + 0.0431 s a character of sound at 1.5), whole segments stalled
nowhere at 1.3 or 1.5, and the first rule's pieces stalled more often than whole segments once every piece was made
to cost one standard deviation more, since each cut pays the fixed cost again.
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
    three segments at 1.5. The margin is one standard deviation of the time to make a segment, 0.44 s, rounded: it is
    asked of the piece being decided and never added to the clock."""

    fixed_s: float = 0.80
    per_character_s: float = 0.0234
    spoken_s_per_character: float = 0.07  # of sound, at speed 1.0
    margin_s: float = 0.4

    def to_make(self, characters: int) -> float:
        return self.fixed_s + self.per_character_s * characters

    def most_made_in(self, seconds: float) -> float:
        """The most characters a piece ready within `seconds`, margin included, can have."""
        spare = seconds - self.fixed_s - self.margin_s
        if spare < 0:
            return 0
        return spare / self.per_character_s if self.per_character_s else math.inf


_MARK = re.compile("[,;:—] ")  # the space keeps a comma inside a number (`27,5`) from being a cut


def paced(segments: Sequence[Segment], speed: float, pauses_ms: Mapping[Pause, int], cost: Cost = Cost(),
          opening: int = 110, late: float = 0.5, least: int = 25) -> list[Segment]:
    """`segments` as a reading at `speed` is given them. One that opens the reading and has more than `opening`
    characters is cut within them; a later one expected ready more than `late` seconds after the sound before it has
    ended is cut to what would be in time. Both only at a mark that leaves `least` characters on each side."""
    pieces: list[Segment] = []
    waiting = list(reversed(segments))
    made = ends = 0.0  # when the last piece was made, and when its sound and the pause after it are over
    while waiting:
        segment = waiting.pop()
        room = cost.most_made_in(ends - made + late) if pieces else opening
        if len(segment.text) > room and (cut := _cut(segment, room, least)):
            segment, rest = cut
            waiting.append(rest)
        pieces.append(segment)
        characters = len(segment.text)
        made += cost.to_make(characters)
        ends = max(made, ends) + cost.spoken_s_per_character * characters / speed + pauses_ms[segment.pause] / 1000
    return pieces


def _cut(segment: Segment, room: float, least: int) -> tuple[Segment, Segment] | None:
    """The longest piece of at most `room` characters that ends at a mark of the text, and the rest, each of `least`
    characters or more. The mark stays with its piece, which is followed by a clause's pause."""
    text = segment.text
    last = int(min(room, len(text)))
    places = [mark.start() + 1 for mark in _MARK.finditer(text, 0, last + 1)
              if mark.start() + 1 >= least and len(text) - mark.end() >= least]
    if not places:
        return None
    return (replace(segment, text=text[:places[-1]], pause=Pause.CLAUSE),
            replace(segment, text=text[places[-1]:].strip()))

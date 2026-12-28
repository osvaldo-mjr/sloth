"""Cuts Blocks into the Segments the voice speaks one at a time, each followed by the named pause that comes after it
and read in the language of the block it came from.

The voice ignores line breaks and pauses irregularly on punctuation, so the cutting and the silences are ours. The
language is told block by block (`detect.languages_of`), so a change of voice lands where the text already pauses; a
block is cleaned and cut into sentences in its language, and only a Portuguese one is given the pronunciation table,
whose spoken forms are Portuguese spellings an English phonemizer would read as nonsense.
"""

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from enum import StrEnum

from sloth.blocks import Block, Kind
from sloth.speech.detect import languages_of
from sloth.speech.pronounce import pronouncer
from sloth.speech.rules import clean


class Pause(StrEnum):
    CLAUSE = "clause"
    SENTENCE = "sentence"
    LINE = "line"
    ITEM = "item"
    CELL = "cell"
    PARAGRAPH = "paragraph"
    HEADING = "heading"
    END = "end"


@dataclass(frozen=True, slots=True)
class Segment:
    text: str  # what is handed to the voice, never empty
    pause: Pause  # the silence that follows it
    language: str = "pt"  # "pt" or "en": the voice and the phonemizer it is read with


CODE_BLOCK_WORDS = {"pt": "trecho de código", "en": "code block"}
MAX_SEGMENT_CHARS = 240

# A run of pieces, each with the pause after it; the last one's pause is None until whatever follows is known.
_Run = list[tuple[str, Pause | None]]


def segments_from_blocks(blocks: Sequence[Block], pronunciations: Mapping[str, str],
                         english: bool = True) -> list[Segment]:
    """With `english` false every block is Portuguese and no language is told, as before English was read."""
    languages = _languages(blocks) if english else ["pt"] * len(blocks)
    say = {"pt": pronouncer(pronunciations), "en": pronouncer({})}  # the table is read once, not once a sentence
    spoken = [(block, language, run) for block, language in zip(blocks, languages)
              if (run := _block(block, say[language], language))]
    segments: list[Segment] = []
    for index, (block, language, run) in enumerate(spoken):
        following = spoken[index + 1][0] if index + 1 < len(spoken) else None
        segments += [Segment(text, pause or _after(block, run[-1][0], following), language) for text, pause in run]
    if segments:
        segments[-1] = replace(segments[-1], pause=Pause.END)
    return segments


def _languages(blocks: Sequence[Block]) -> list[str]:
    """One language per block. A code block gives no text, so it takes its neighbours' language; a heading belongs to
    what follows it."""
    texts = ["" if block.kind is Kind.CODE else " ".join(block.cells) if block.kind is Kind.ROW else block.text
             for block in blocks]
    return languages_of(texts, [block.kind is Kind.HEADING for block in blocks])


def _after(block: Block, last_spoken: str, following: Block | None) -> Pause:
    """The pause after a block's last piece, whose text is `last_spoken`. `following` is the next block that says
    something."""
    next_kind = following.kind if following else None
    if block.kind is Kind.PARAGRAPH and next_kind is Kind.ITEM and last_spoken.endswith(":"):
        return Pause.ITEM  # "O que fazer:" and the list it introduces are one breath apart, as items are
    if block.kind is Kind.HEADING:
        return Pause.HEADING
    if block.kind is Kind.ITEM:
        return Pause.ITEM if next_kind is Kind.ITEM else Pause.PARAGRAPH
    if block.kind is Kind.ROW:
        return Pause.LINE if next_kind is Kind.ROW else Pause.PARAGRAPH
    return Pause.PARAGRAPH


def _block(block: Block, say: Callable[[str], str], language: str) -> _Run:
    """`say` is the pronunciation table as a function of a text (`pronouncer`)."""
    if block.kind is Kind.CODE:
        return [(CODE_BLOCK_WORDS[language], None)]
    if block.kind is Kind.ROW:
        return _joined([_clauses(say(clean(cell, language))) for cell in block.cells], Pause.CELL)
    lines = [
        _joined([_clauses(say(sentence))
                 for sentence in _sentences(clean(line, language), language)], Pause.SENTENCE)
        for line in block.text.split("\n")
    ]
    run = _joined(lines, Pause.LINE)
    if run and block.kind is Kind.ITEM and block.number is not None:
        run[0] = (f"{block.number}. {run[0][0]}", run[0][1])
    return run


def _joined(runs: list[_Run], pause: Pause) -> _Run:
    """One run out of several, with `pause` between them; empty runs say nothing and leave no pause."""
    out: _Run = []
    for run in runs:
        if run:
            if out:
                out[-1] = (out[-1][0], pause)
            out += run
    return out


# -- sentences ---------------------------------------------------------------------------------------------------

_SENTENCE_END = re.compile(r"[.!?…]+[\"'”’»)\]]*\s+|:\s+(?=\S)")
_OPENERS = "\"'“‘«([¿¡"
_ABBREVIATIONS = {"pt": frozenset({"sr", "sra", "dr", "dra", "prof", "pág", "nº", "vs"}),
                  "en": frozenset({"mr", "mrs", "ms", "dr", "vs", "etc"})}
_LAST_WORD = re.compile(r"(\w+)$")
# How far back from a period the word before it is looked for. Longer than every abbreviation, so a word cut by the
# window is longer than any of them and is never a single letter either: the answer is the one the whole line gives,
# and each sentence end costs the same however long the line is.
_LOOK_BACK = 20


def _sentences(line: str, language: str) -> list[str]:
    """A sentence ends at . ! ? … (and a closing quote or bracket) before an uppercase letter, a digit or an opener,
    and a piece ends at a colon followed by a space and more text, whatever letter comes next. A period after one of
    the language's abbreviations, or after a single letter, ends nothing."""
    abbreviations = _ABBREVIATIONS[language]
    sentences, start = [], 0
    for end in _SENTENCE_END.finditer(line):
        if end.group().startswith(":"):
            sentences.append(line[start:end.start() + 1].strip())
            start = end.end()
            continue
        following = line[end.end():end.end() + 1]
        if not (following.isupper() or following.isdigit() or (following and following in _OPENERS)):
            continue
        if end.group().rstrip() == "." and _abbreviated(line[max(0, end.start() - _LOOK_BACK):end.start()],
                                                        abbreviations):
            continue
        sentences.append(line[start:end.end()].strip())
        start = end.end()
    sentences.append(line[start:].strip())
    return [sentence for sentence in sentences if sentence]


def _abbreviated(before: str, abbreviations: frozenset[str]) -> bool:
    """True when the period just after `before` closes an abbreviation or a single letter, not a sentence."""
    word = _LAST_WORD.search(before)
    if not word:
        return False
    word = word.group(1)
    return word.casefold() in abbreviations or (len(word) == 1 and word.isalpha())


def _clauses(sentence: str) -> _Run:
    """A sentence too long for one breath, cut at its last "; " or ", " that fits (the last space if none)."""
    pieces = []
    while len(sentence) > MAX_SEGMENT_CHARS:
        cut = max(sentence.rfind(", ", 0, MAX_SEGMENT_CHARS + 1), sentence.rfind("; ", 0, MAX_SEGMENT_CHARS + 1))
        if cut > 0:
            left, sentence = sentence[:cut + 1], sentence[cut + 2:]
        elif (space := sentence.rfind(" ", 0, MAX_SEGMENT_CHARS + 1)) > 0:
            left, sentence = sentence[:space], sentence[space + 1:]
        else:  # one word longer than a segment: cut it where the length runs out
            left, sentence = sentence[:MAX_SEGMENT_CHARS], sentence[MAX_SEGMENT_CHARS:]
        pieces.append(left.strip())
        sentence = sentence.strip()
    pieces.append(sentence)
    return _joined([[(piece, None)] for piece in pieces if piece], Pause.CLAUSE)

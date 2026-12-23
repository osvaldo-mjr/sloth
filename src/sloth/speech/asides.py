"""Says the marks that set a passage apart from the sentence around it: a parenthesis and a quotation are announced in
words, as a person dictating does, and a dash is kept as the breath it already is.

The words are an argument, Portuguese by default ("abre parênteses", "abre aspas") and English for an English passage
("open parenthesis", "quote"); everything else, what is an aside, how many words make a quotation and where the commas
go, is one rule for both languages.

The voice cannot lower its tone for an aside the way a person reading aloud does, so without a word nothing tells the
listener that one began or ended. The commas around the words are the breath. Each step works on one cleaned line,
which is what "the same paragraph" means for a mark that has to find its partner, and each costs one walk over the
line: a mark is paired once, from a stack, and no step looks back along the text from a mark.

The dash is measured and not guessed. On 2026-12-23, `pf_dora` at speed 1.3 was given "O leitor — que roda na placa —
ficou rápido." written with an em dash, with commas and with nothing. The em dash and the commas came out 2.05 s long
each, with silences of 46 to 77 ms at the same places, to within 6 ms; the en dash and the hyphen came out exactly as
the version with nothing did (2.11 s, the same silences), because neither is in the voice's alphabet and both are
dropped. A second sentence agreed: 1.88 s with the em dash, 1.86 s with commas, 1.77 s with nothing. So an em dash is
left as written, and an en dash, which says nothing to the voice, is made a comma.
"""

import re
from itertools import accumulate

_ATTACHES = ".,;:!?…)]}\"”’»'"  # what can follow a closing mark with no separator of ours: it is punctuation already
_DASHES = ("—", "–")  # after a closing mark a dash takes a space and no comma: the dash is the breath
_ENDS_SENTENCE = ".!?…"
_NO_COMMA_AFTER = ",;:—–-"  # a comma is already there, or a dash that is a breath
_OPENERS = "([{“«‘\"'"
_Marks = dict[int, tuple[bool, str]]  # index of a character -> (it opens, the words that replace it)


def _capital(words: str) -> str:
    return words[0].upper() + words[1:]


def _opening(words: str, last: str, glued_opener: bool) -> str:
    """What replaces an opening mark. `last` is the last character said before it, "" at the start of the text. The
    comma is the breath before the words, and is not doubled beside punctuation that is already there.
    `glued_opener`: the character right before the mark, with no space between, is a bracket or a quotation mark."""
    if not last:
        return _capital(words) + ","
    if glued_opener:
        return words + ","
    if last in _ENDS_SENTENCE:
        return " " + _capital(words) + ","
    if last in _NO_COMMA_AFTER:
        return f" {words},"
    return f", {words},"


def _closing(words: str, last: str, following: str, next_is_mark: bool) -> tuple[str, str]:
    """What replaces a closing mark, and the separator after it. `following` is the character that comes next once a
    space is skipped, "" at the end. A full stop that was already there ends the sentence the mark closes, so a
    capital after the mark starts a new one."""
    ended = last in _ENDS_SENTENCE
    if ended:
        head = " " + _capital(words)
    elif last in _NO_COMMA_AFTER:
        head = " " + words
    else:
        head = ", " + words
    if not following:
        return head, ""
    if next_is_mark:
        return head, ","
    if following in _ATTACHES or following in _DASHES:
        return head, ""
    return head, "." if ended and following.isupper() else ","


def _wrap(text: str, marks: _Marks) -> str:
    out: list[str] = []
    last, pos, after_mark, join = "", 0, False, False
    for index in sorted(marks):
        opens, words = marks[index]
        chunk = text[pos:index]
        chunk = (chunk.lstrip() if after_mark else chunk).rstrip()
        if chunk:
            if join:
                out.append(" ")
            out.append(chunk)
            last = chunk[-1]
        if opens:
            glued = index > 0 and text[index - 1] in _OPENERS and index - 1 not in marks
            out.append(_opening(words, last, glued))
            last, join = ",", True
        else:
            following_at = index + 2 if text[index + 1:index + 2] == " " else index + 1
            following = text[following_at:following_at + 1]
            head, separator = _closing(words, last, following, following_at in marks)
            out.append(head + separator)
            last, join = (separator or head[-1]), bool(separator) or following in _DASHES
        pos, after_mark = index + 1, True
    tail = text[pos:].lstrip() if after_mark else text[pos:]
    if tail:
        out.append(" " + tail if join else tail)
    return "".join(out)


# -- parentheses -----------------------------------------------------------------------------------------------------

_PARENTHESIS = re.compile(r"[()]")
# `(a)`, `(1)`, `(12)` and `(iv)` number an item of a list written along a sentence; they are no aside.
_NUMBERS_AN_ITEM = re.compile(r"[^\W\d_]|\d{1,2}|[ivx]{2,4}|[IVX]{2,4}")


def _is_smiley(text: str, index: int) -> bool:
    """`:)`, `;)` and `:(` standing as a word of their own, not a mark that opens or closes an aside."""
    if index < 1 or text[index - 1] not in ":;" or (index > 1 and not text[index - 2].isspace()):
        return False
    return text[index] == ")" or not text[index + 1:index + 2].strip()


def _parenthesis_marks(text: str, opening: str, closing: str) -> _Marks:
    """Every pair that is an aside: the two marks pair up as brackets do, in the same paragraph, and are left as
    written when the opening one touches the word before it (`f(x)`, `arquivo(s)`, `print()`), when nothing that can be
    said stands between them, when what stands between them numbers an item (`(a)`, `(1)`, `(iv)`), or when one is a
    smiley. A list marker (`a)`, `1)`) has no partner and stays."""
    said_before = list(accumulate((c.isalnum() for c in text), initial=0))  # characters said, up to each index
    marks: _Marks = {}
    stack: list[tuple[int, bool]] = []  # where a `(` stands, and whether it is an aside's
    for match in _PARENTHESIS.finditer(text):
        index = match.start()
        if text[index] == "(":
            before = text[index - 1] if index else ""
            glued = bool(before) and (before.isalnum() or before in "_)]}")
            stack.append((index, not glued and not _is_smiley(text, index)))
        elif stack and not _is_smiley(text, index):
            opened, is_aside = stack.pop()
            if (is_aside and said_before[index] > said_before[opened]
                    and not _NUMBERS_AN_ITEM.fullmatch(text, opened + 1, index)):
                marks[opened] = (True, opening)
                marks[index] = (False, closing)
    return marks


def parentheses_in_words(text: str, opening: str = "abre parênteses", closing: str = "fecha parênteses") -> str:
    """`O arquivo (config.json) fica aqui.` is `O arquivo, abre parênteses, config.json, fecha parênteses, fica aqui.`
    `opening` and `closing` are the words said in place of the two marks."""
    marks = _parenthesis_marks(text, opening, closing) if "(" in text else {}
    return _wrap(text, marks) if marks else text


# -- quotation marks -------------------------------------------------------------------------------------------------

_QUOTE = re.compile("[\"“”«»'‘’]")
_FAMILY = {'"': "double", "“": "double", "”": "double", "«": "guillemet", "»": "guillemet", "'": "single",
           "‘": "single", "’": "single"}
_BEFORE_OPENING = "([{—–"
_AFTER_CLOSING = ".,;:!?…)]}—–"
_WORD = re.compile(r"\w+(?:['’-]\w+)*")  # `d'água`, `don't` and `guarda-chuva` are one word each
_MOST_WORDS_NOT_QUOTED = 3  # three words are a term or a name; four are said by somebody


def _quote_marks(text: str, opening: str, closing: str) -> _Marks:
    """The pairs that wrap four words or more. A straight mark opens where a word could begin and closes where one has
    ended, so an apostrophe inside a word is no mark, and `15"` closes nothing because nothing is open."""
    starts = [0] * (len(text) + 1)
    for word in _WORD.finditer(text):
        starts[word.start() + 1] = 1
    words_before = list(accumulate(starts))  # words begun in text[:index]
    marks: _Marks = {}
    stack: list[tuple[int, str]] = []
    open_count = {family: 0 for family in set(_FAMILY.values())}
    for match in _QUOTE.finditer(text):
        index, mark = match.start(), match.group()
        family = _FAMILY[mark]
        before = text[index - 1] if index else ""
        after = text[index + 1] if index + 1 < len(text) else ""
        straight = mark in "\"'"
        # `“` and `«` are marks wherever they stand; the others must stand where a word begins or has ended, because
        # `'` and `’` are also an apostrophe, and `"` is also an inch.
        can_open = mark in "“«" or (mark in "‘" or straight) and bool(after) and not after.isspace() and (
            mark == "‘" or not before or before.isspace() or before in _BEFORE_OPENING)
        word_ended = bool(before) and not before.isspace() and (
            not after or after.isspace() or after in _AFTER_CLOSING)
        can_close = mark in "”»" or (mark == "’" or straight) and word_ended
        if open_count[family] and can_close:
            while stack[-1][1] != family:
                open_count[stack.pop()[1]] -= 1
            opened, _ = stack.pop()
            open_count[family] -= 1
            if words_before[index] - words_before[opened + 1] > _MOST_WORDS_NOT_QUOTED:
                marks[opened] = (True, opening)
                marks[index] = (False, closing)
        elif can_open:
            stack.append((index, family))
            open_count[family] += 1
    return marks


def quotations_in_words(text: str, opening: str = "abre aspas", closing: str = "fecha aspas") -> str:
    """`Ela disse "pode construir agora" e saiu.` is `Ela disse, abre aspas, pode construir agora, fecha aspas, e
    saiu.` A word, a button's name or a term between marks stays as written. `opening` and `closing` are the words
    said in place of the two marks."""
    marks = _quote_marks(text, opening, closing) if _QUOTE.search(text) else {}
    return _wrap(text, marks) if marks else text


# -- dashes ----------------------------------------------------------------------------------------------------------

_DIALOGUE_DASH = re.compile(r"[—–]\s*")
_SPACED_EN_DASH = re.compile(r"(?<=\S) –(?=\s|$)")


def _en_dash_as_breath(match: re.Match) -> str:
    text = match.string
    before, after = text[match.start() - 1], text[match.end() + 1:match.end() + 2]
    if before.isdigit() and after.isdigit():
        return match.group()  # a range, `10 – 20`, which is no aside and was never said either
    if not after.strip() or before in ",;:.!?…":
        return ""
    return ","


def dashes_as_breaths(text: str) -> str:
    """A dash that opens the line is a speaker's change and is dropped. A spaced em dash inside a sentence is left: the
    voice breathes at it as at a comma. A spaced en dash is not in the voice's alphabet and is a comma here. A hyphen
    is never touched."""
    if text.startswith(("—", "–")):
        text = _DIALOGUE_DASH.sub("", text, count=1)
    return _SPACED_EN_DASH.sub(_en_dash_as_breath, text) if " –" in text else text

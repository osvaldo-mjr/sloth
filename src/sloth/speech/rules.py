"""Cleans one piece of text: takes out what a listener should not hear, writes out in words the few written forms the
voice would misread (a size after a number, a time like 15h30), and leaves the rest as it was written.

`clean` runs an ordered list of small named steps. A rule is added as one function in `_STEPS` and one test line.
"""

import re
import unicodedata

# -- what counts as an emoji, a decoration or an arrow ------------------------------------------------------------
# The one place that decides it, by Unicode ranges. There is no emoji library on purpose: these ranges are the
# pictographs an assistant writes, and a symbol missing here is added here.

_EMOJI = (
    (0x1F000, 0x1FAFF),  # pictographs, emoticons, transport, flags' regional letters, skin tones
    (0x2600, 0x27BF),  # miscellaneous symbols and dingbats: ☀ ⚠ ✅ ✔ ❌ ❤ ✨ ★
    (0x231A, 0x231B), (0x2328, 0x2328), (0x23CF, 0x23CF), (0x23E9, 0x23FA),  # ⌚ ⌛ ⌨ ⏏ ⏩ … ⏺
    (0x3030, 0x3030), (0x303D, 0x303D), (0x3297, 0x3297), (0x3299, 0x3299),  # 〰 〽 ㊗ ㊙
)
_TRAVELS_WITH_EMOJI = (
    (0xFE00, 0xFE0F),  # variation selectors: ⚠ followed by one is drawn as ⚠️
    (0x20E3, 0x20E3),  # the keycap around 1️⃣, which leaves its digit
    (0xE0100, 0xE01EF),  # variation selectors supplement
)  # the zero-width joiner and the tag letters of a subdivision flag go with the zero-width characters
_DECORATION = (
    (0x2500, 0x25FF),  # box drawing, blocks and geometric shapes: ─ │ ┌ █ ■ ● ◦ ▶
    (0x2B00, 0x2BFF),  # ⬛ ⬜ ⭐ ⭕
    (0x2022, 0x2023), (0x2043, 0x2043), (0x2219, 0x2219),  # bullets • ‣ ⁃ ∙
)
# Below the pictographs, every symbol Unicode names an arrow: → ⇒ ➜ ➡ ⬅ ↩ ...
_ARROWS = frozenset(chr(c) for c in range(0x2190, 0x2C00) if "ARROW" in unicodedata.name(chr(c), ""))


def _marking(*ranges: tuple[tuple[int, int], ...]) -> dict[int, str]:
    """A str.translate table that marks every character of `ranges`, arrows excepted, as removed. A table rather than
    a test per character, so a long line costs a lookup per character and not a walk through the ranges."""
    return {code: _REMOVED for group in ranges for low, high in group for code in range(low, high + 1)
            if chr(code) not in _ARROWS}


# -- the steps, in order -----------------------------------------------------------------------------------------


def _compose(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def _drop_invisible(text: str) -> str:
    """Zero-width and control characters out; whitespace stays for the last step to collapse."""
    return "".join(c for c in text if c.isspace() or unicodedata.category(c) not in ("Cc", "Cf"))


_REMOVED = "\x00"  # control characters are gone by now, so this one can only mean "a symbol was taken out here"
# `(?<!\s)`: a match starts only where a run of spaces does. Without it the search retries from every space of a long
# run and a line of them costs its length squared; the leftmost match is the same either way.
_REMOVED_RUN = re.compile(rf"(?<!\s)\s*{_REMOVED}+(?=(\w)?)")


def _remove(text: str, marking: dict[int, str]) -> str:
    """Takes out every character `marking` marks, with the space before it. A space is put back only when a word
    follows, so `Pronto ✅.` is `Pronto.` and `*Feito ✅*` keeps its emphasis closed, while `Feito✅O` is still two
    words."""
    return _REMOVED_RUN.sub(lambda m: " " if m.group(1) else "", text.translate(marking))


_EMOJI_MARKING = _marking(_EMOJI, _TRAVELS_WITH_EMOJI)
_DECORATION_MARKING = _marking(_DECORATION)
# A text symbol followed by the emoji selector is drawn as an emoji (ℹ️ ‼️ ⁉️) and goes with it. ASCII is left out:
# 1️⃣'s digit stays, and an arrow drawn so is still an arrow, which becomes a comma like any other.
_DRAWN_AS_EMOJI = re.compile("[^\x00-\x7f]\ufe0f")


def _drop_emoji(text: str) -> str:
    text = _DRAWN_AS_EMOJI.sub(lambda m: m.group() if m.group()[0] in _ARROWS else _REMOVED, text)
    return _remove(text, _EMOJI_MARKING)


_ARROW = "(?:[" + re.escape("".join(sorted(_ARROWS))) + "]|-+>|=+>)"
_ARROW_RUN = re.compile(rf"(?<!\s)\s*{_ARROW}(?:\s*{_ARROW})*\s*")  # (?<!\s): as for _REMOVED_RUN


def _arrows_to_commas(text: str) -> str:
    """`A → B` is `A, B`. An arrow at the very start or end of the text is simply removed."""
    return _ARROW_RUN.sub(lambda m: "" if m.start() == 0 or m.end() == len(text) else ", ", text)


def _drop_decoration(text: str) -> str:
    return _remove(text, _DECORATION_MARKING)


_MARKDOWN = (
    (re.compile(r"!\[([^\]]*)\]\([^)]*\)"), r"\1"),  # ![alt](url) is its alt
    (re.compile(r"\[([^\]]+)\]\([^)]*\)"), r"\1"),  # [text](url) is its text
    # Emphasis has one shape: its markers touch its content and no word, so 2**3, 2*3 and snake_case stay, and a
    # run like ***** is left whole for _drop_symbol_runs. Its content never holds its own marker, so the search from
    # each opener stops at the next marker and a line full of openers costs its length, not its length squared. The
    # price: `_snake_case_` keeps its outer underscores (`**a *b* c**` and `*2*3*` were never emphasis anyway).
    (re.compile(r"(?<![\w*])\*\*(?![\s*])((?:(?!\*\*).)+?)(?<!\s)\*\*(?![\w*])"), r"\1"),
    (re.compile(r"(?<![\w_])__(?![\s_])((?:(?!__).)+?)(?<!\s)__(?![\w_])"), r"\1"),
    (re.compile(r"(?<![\w~])~~(?![\s~])((?:(?!~~).)+?)(?<!\s)~~(?![\w~])"), r"\1"),
    (re.compile(r"(?<![\w*])\*(?![\s*])([^*\n]+?)(?<!\s)\*(?![\w*])"), r"\1"),
    (re.compile(r"(?<![\w_])_(?![\s_])([^_\n]+?)(?<!\s)_(?![\w_])"), r"\1"),
    (re.compile(r"`"), ""),
    (re.compile(r"^\s*#+(?:\s+|$)"), ""),  # a heading's leading #, but C# stays
)


def _drop_markdown(text: str) -> str:
    for pattern, replacement in _MARKDOWN:
        text = pattern.sub(replacement, text)
    return text


# the host, without www., then the rest of the address up to a space, leaving punctuation that ends the sentence
_BARE_ADDRESS = re.compile(r"https?://(?:www\.)?([^\s/?#:]+?)(?::\d+)?(?:[/?#]\S*?)?(?=[.,;:!?)\]\"']*(?:\s|$))")


def _addresses_to_hosts(text: str) -> str:
    return _BARE_ADDRESS.sub(r"link \1", text)


_SYMBOL_RUN = re.compile(r"[-=_*~#]{3,}")


def _drop_symbol_runs(text: str) -> str:
    return _SYMBOL_RUN.sub(" ", text)


def _collapse_whitespace(text: str) -> str:
    return " ".join(text.split())


# Both rules below run on collapsed text, so "one space" also covers the no-break space a browser copies, and both
# start a number only where no letter, digit or decimal separator stands before it: a number begins there once.
_NUMBER_START = r"(?<![\w.,])"

# A size after a number: `2 GB` is not "dois gê bê". Spelled with "ai" on purpose: the voice's phonemizer says
# "gigabytes" as "gigabítis" and "gigabaites" right.
_SIZE = re.compile(rf"{_NUMBER_START}(\d+(?:[.,]\d+)*) ?(KB|kB|MB|GB|TB)(?!\w)")
_SIZE_WORDS = {"KB": "quilobaite", "kB": "quilobaite", "MB": "megabaite", "GB": "gigabaite", "TB": "terabaite"}


def _sizes_to_words(text: str) -> str:
    return _SIZE.sub(lambda m: f"{m.group(1)} {_SIZE_WORDS[m.group(2)]}{'' if m.group(1) == '1' else 's'}", text)


# A time as a whole token: `15h30` is not "quinze agá trinta". Minutes are two digits, 00 to 59, `min` optional.
_TIME = re.compile(rf"{_NUMBER_START}(\d{{1,2}})h(?:([0-5]\d)(?:min)?)?(?!\w)")
# The voice reads a digit before "hora" as masculine ("um hora", "dois horas"), so the feminine hours are written.
_FEMININE_HOURS = {0: "zero hora", 1: "uma hora", 2: "duas horas", 21: "vinte e uma horas", 22: "vinte e duas horas"}


def _time_in_words(match: re.Match) -> str:
    hour = int(match.group(1))
    if hour > 23:
        return match.group()
    said = _FEMININE_HOURS.get(hour, f"{hour} horas")
    minutes = int(match.group(2) or 0)
    if minutes:
        said += f" e {minutes} {'minuto' if minutes == 1 else 'minutos'}"
    return said


def _times_to_words(text: str) -> str:
    return _TIME.sub(_time_in_words, text)


def _nothing_to_say(text: str) -> str:
    return text if any(c.isalnum() for c in text) else ""


_STEPS = (
    _compose,
    _drop_invisible,
    _drop_emoji,
    _arrows_to_commas,
    _drop_decoration,
    _drop_markdown,
    _addresses_to_hosts,
    _drop_symbol_runs,
    _collapse_whitespace,
    _sizes_to_words,
    _times_to_words,
    _nothing_to_say,
)


def clean(text: str) -> str:
    """One piece of text in, the same text without what is not read; "" when nothing is left to say."""
    for step in _STEPS:
        text = step(text)
    return text

"""Cleans one piece of text: takes out what a listener should not hear, rewrites the few written forms the voice would
misread (an amount of money, a date, a time like 15h30 or 15:30, a size after a number, a number's separators) as a
person says them, and leaves the rest as it was written.

`clean` runs an ordered list of small named steps. A rule is added as one function in `_STEPS` and one test line. The
last three steps, which say parentheses, quotations and dashes, live in `asides.py` and are listed here in their order.
"""

import re
import unicodedata
from typing import NamedTuple

from sloth.speech.asides import dashes_as_breaths, parentheses_in_words, quotations_in_words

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


# The rules below run on collapsed text, so "one space" also covers the no-break space a browser copies, and each
# starts a number only where no letter, digit or decimal separator stands before it: a number begins there once.
_NUMBER_START = r"(?<![\w.,])"

# -- an amount of money ---------------------------------------------------------------------------------------------
# `$9,000` is not "dólar nove vírgula zero zero zero": an amount is said as a person says it, the number first and the
# currency's name after it. It runs before the size and time rules, which reshape a number, and after the markdown and
# address steps, so `**$9,000**` has lost its asterisks and a `$` inside an address has gone with the address.


class _Currency(NamedTuple):
    one: str
    many: str
    feminine: bool = False


_DOLLAR, _REAL, _EURO = _Currency("dólar", "dólares"), _Currency("real", "reais"), _Currency("euro", "euros")
_POUND = _Currency("libra", "libras", feminine=True)
_SIGN_BEFORE = {"US$": _DOLLAR, "U$": _DOLLAR, "$": _DOLLAR, "USD": _DOLLAR, "R$": _REAL, "BRL": _REAL,
                "€": _EURO, "EUR": _EURO, "£": _POUND, "GBP": _POUND}
_SIGN_AFTER = {sign: currency for sign, currency in _SIGN_BEFORE.items() if sign == "€" or sign.isalpha()}

_THOUSAND, _MILLION = ("mil", "mil"), ("milhão", "milhões")
_BILLION, _TRILLION = ("bilhão", "bilhões"), ("trilhão", "trilhões")
_MAGNITUDE_LETTER = {"k": _THOUSAND, "K": _THOUSAND, "m": _MILLION, "M": _MILLION, "MM": _MILLION,
                     "b": _BILLION, "B": _BILLION, "T": _TRILLION}  # glued to the number: `$9k`, `$2.5M`
_MAGNITUDE_WORD = {  # glued or after one space, in any capitalisation: `$9 mil`, `R$ 3 bi`, `$2.5 Million`
    "mil": _THOUSAND, "thousand": _THOUSAND,
    **dict.fromkeys(("mi", "mn", "million", "millions", "milhão", "milhões", "milhao", "milhoes"), _MILLION),
    **dict.fromkeys(("bi", "bn", "billion", "billions", "bilhão", "bilhões", "bilhao", "bilhoes"), _BILLION),
    **dict.fromkeys(("tri", "tn", "trillion", "trillions", "trilhão", "trilhões", "trilhao", "trilhoes"), _TRILLION),
}


def _alternatives(written) -> str:
    return "|".join(re.escape(w) for w in sorted(written, key=len, reverse=True))


# Atomic, so a number that turns out not to end a word (`$9,000abc`) is left whole rather than retried shorter.
_AMOUNT_NUMBER = r"(?P<number>(?>\d+(?:[.,]\d+)*))"
_AMOUNT_MAGNITUDE = (rf"(?:(?P<letter>{_alternatives(_MAGNITUDE_LETTER)})"
                     rf"|(?i: ?(?P<word>{_alternatives(_MAGNITUDE_WORD)})))?")
# A sign before its number (`$9,000`, `R$ 9.000,00`), or `€` or a code after it (`50€`, `9,000 USD`). No letter and
# no other `$` touches the sign, so `A$5` and `C$ 10`, which are other dollars, are left as written.
_AMOUNT_SIGN_FIRST = re.compile(
    rf"(?<![\w$])(?P<sign>{_alternatives(_SIGN_BEFORE)}) ?{_AMOUNT_NUMBER}{_AMOUNT_MAGNITUDE}(?!\w)")
_AMOUNT_SIGN_LAST = re.compile(
    rf"{_NUMBER_START}{_AMOUNT_NUMBER}{_AMOUNT_MAGNITUDE} ?(?P<sign>{_alternatives(_SIGN_AFTER)})(?!\w)")
_SEPARATOR = re.compile(r"[.,]")
_MOST_DIGITS = 15  # a longer number is no amount or count anybody says, and is left as it was written


def _thousands_digits(written: str) -> str | None:
    """`9,000` and `1.234.567` as their digits: every separator is the same one and is followed by exactly three
    digits, after a first group of one to three digits that does not start with zero. None for anything else,
    `1,23,456`, `0,125` and `1.2.3` among them."""
    groups = _SEPARATOR.split(written)
    if (len(groups) < 2 or len(set(_SEPARATOR.findall(written))) != 1 or not 1 <= len(groups[0]) <= 3
            or groups[0][0] == "0" or any(len(group) != 3 for group in groups[1:])):
        return None
    return "".join(groups)


def _amount_value(written: str) -> tuple[int, str] | None:
    """`9,000.50` and `9.000,50` are (9000, "50"): a last separator followed by one or two digits begins the decimals,
    and every other separator is followed by three digits and is the same one, in either style. None when the groups
    do not agree (`1,234.567`, `1,23,456`, `0.125`), which leaves the amount as it was written. So does a number of
    more than 15 digits, which Python would also refuse to turn into an integer once it passed 4300."""
    whole, decimals, decimal_mark = written, "", None
    last = max(written.rfind("."), written.rfind(","))
    if last != -1 and len(written) - last - 1 <= 2:
        whole, decimals, decimal_mark = written[:last], written[last + 1:], written[last]
    digits = whole
    if _SEPARATOR.search(whole):
        digits = _thousands_digits(whole)
        if digits is None or (decimal_mark and decimal_mark in whole):
            return None
    return (int(digits), decimals) if len(digits) <= _MOST_DIGITS else None


_FEMININE_UNITS = ("zero", "uma", "duas", "três", "quatro", "cinco", "seis", "sete", "oito", "nove", "dez", "onze",
                   "doze", "treze", "quatorze", "quinze", "dezesseis", "dezessete", "dezoito", "dezenove")
_TENS = ("", "", "vinte", "trinta", "quarenta", "cinquenta", "sessenta", "setenta", "oitenta", "noventa")
_FEMININE_HUNDREDS = ("", "cento", "duzentas", "trezentas", "quatrocentas", "quinhentas", "seiscentas", "setecentas",
                      "oitocentas", "novecentas")


def _feminine_below_thousand(number: int) -> str:
    if number == 100:
        return "cem"
    hundreds, rest = divmod(number, 100)
    tens, units = divmod(rest, 10) if rest >= 20 else (0, rest)
    return " e ".join(word for word in (_FEMININE_HUNDREDS[hundreds], _TENS[tens], _FEMININE_UNITS[units] if units
                                        else "") if word)


def _count(number: int, currency: _Currency) -> str:
    """The number as the voice should read it before `currency`. The voice reads every digit in the masculine ("dois
    libras", "duzentos libras"), so before a feminine currency a number below a million is written out in words;
    above it the millions are masculine anyway, and the rest is left in digits."""
    if not currency.feminine or not 0 < number < 1_000_000:
        return str(number)
    thousands, rest = divmod(number, 1000)
    said = [] if not thousands else ["mil" if thousands == 1 else f"{_feminine_below_thousand(thousands)} mil"]
    if rest:
        said.append(_feminine_below_thousand(rest))
    return (" e " if thousands and rest and (rest < 100 or rest % 100 == 0) else " ").join(said)


def _units_and_cents(whole: int, cents: int, currency: _Currency) -> str:
    said = []
    if whole or not cents:
        de = " de" if whole >= 1_000_000 and whole % 1_000_000 == 0 else ""  # "um milhão de dólares"
        said.append(f"{_count(whole, currency)}{de} {currency.one if whole == 1 else currency.many}")
    if cents:
        said.append(f"{cents} {'centavo' if cents == 1 else 'centavos'}")
    return " e ".join(said)


def _scaled(whole: int, decimals: str, magnitude: tuple[str, str], currency: _Currency) -> str:
    """With a magnitude the decimals are a fraction, written the Portuguese way, and not cents: `$2.5M` is "2,5 milhões
    de dólares". Only "mil" is not a noun, so only before it does the number agree with a feminine currency."""
    exactly_one = whole == 1 and not decimals
    number = f"{whole},{decimals}" if decimals else _count(whole, currency) if magnitude is _THOUSAND else str(whole)
    if magnitude is _THOUSAND:
        return f"{'' if exactly_one else number + ' '}mil {currency.many}"
    return f"{number} {magnitude[0] if exactly_one else magnitude[1]} de {currency.many}"


def _amount_in_words(match: re.Match) -> str:
    value = _amount_value(match["number"])
    if value is None:
        return match.group()
    whole, decimals = value
    currency = _SIGN_BEFORE[match["sign"]]
    if match["letter"] or match["word"]:
        magnitude = _MAGNITUDE_LETTER[match["letter"]] if match["letter"] else _MAGNITUDE_WORD[match["word"].lower()]
        return _scaled(whole, decimals.rstrip("0"), magnitude, currency)
    return _units_and_cents(whole, int(decimals.ljust(2, "0")) if decimals else 0, currency)


def _amounts_to_words(text: str) -> str:
    return _AMOUNT_SIGN_LAST.sub(_amount_in_words, _AMOUNT_SIGN_FIRST.sub(_amount_in_words, text))

# A size after a number: `2 GB` is not "dois gê bê". Spelled with "ai" on purpose: the voice's phonemizer says
# "gigabytes" as "gigabítis" and "gigabaites" right.
_SIZE = re.compile(rf"{_NUMBER_START}(\d+(?:[.,]\d+)*) ?(KB|kB|MB|GB|TB)(?!\w)")
_SIZE_WORDS = {"KB": "quilobaite", "kB": "quilobaite", "MB": "megabaite", "GB": "gigabaite", "TB": "terabaite"}


def _sizes_to_words(text: str) -> str:
    return _SIZE.sub(lambda m: f"{m.group(1)} {_SIZE_WORDS[m.group(2)]}{'' if m.group(1) == '1' else 's'}", text)


# -- a number with separators -----------------------------------------------------------------------------------------
# `10.000` is not "dez ponto zero zero zero" and `1.5` is not "um cinco": a thousands separator is dropped, since the
# voice reads plain digits right at every size, and any other dot between digits is said "ponto". This reads
# Portuguese, so one comma between digits is a decimal however many digits follow it, and is left as written for the
# voice, which says `3,141` as "três vírgula um quatro um". Commas are thousands only where a decimal is impossible:
# two or more of them (`1,234,567`), or one with a decimal dot after it (`9,000.50`). Beside a currency a single comma
# is thousands too (`$9,000`), and that is the money rule's reading, not this one's. It runs after the money rule,
# which reads its own separators, and after the size rule, which decides a unit's plural from the number as written
# (`2.1 GB` is not "2 ponto 1 gigabaite").
# Atomic, so a number that turns out to be glued to a word (`10,000abc`, `3.12.txt`) is left whole, not retried shorter.
_NUMBER = re.compile(rf"{_NUMBER_START}(?<!:)(?>\d+(?:[.,]\d+)+)(?![.,]?\w)")  # `15:30.5` is no time, no decimal


def _is_address(parts: list[str]) -> bool:
    """Four parts of at most 255, as `192.168.100.200`, which is an address and not a number in the thousands."""
    return len(parts) == 4 and all(int(part) <= 255 for part in parts)


def _dotted(parts: list[str]) -> str:
    """The parts of a number written with dots, said with "ponto" between them: that is how a person says a decimal
    written the English way and a version alike (`1.5`, `3.12`, `1.2.3`), so there is no need to guess which it is. The
    voice reads a decimal part of three or more digits as one number ("ponto cento e vinte e cinco"), so it is written
    digit by digit; a shorter one is read right, even with a zero first ("ponto zero cinco")."""
    if len(parts) == 2 and len(parts[1]) >= 3:
        parts = [parts[0], " ".join(parts[1])]
    return " ponto ".join(parts)


def _number_as_said(match: re.Match) -> str:
    written = match.group()
    if sum(c.isdigit() for c in written) > _MOST_DIGITS:
        return written
    dot_parts = written.split(".") if "," not in written else None
    thousands = _thousands_digits(written) if written.count(",") != 1 else None  # one comma is a decimal: `3,141`
    if thousands and not (dot_parts and _is_address(dot_parts)):
        return thousands
    if dot_parts:  # a whole part with a zero first (`05.01`) is no decimal and no version, and is left as written
        return written if len(dot_parts[0]) > 1 and dot_parts[0][0] == "0" else _dotted(dot_parts)
    whole, dot, decimals = written.rpartition(".")  # `9,000.50`: thousands, then a decimal the English way
    if dot and len(decimals) <= 2 and (grouped := _thousands_digits(whole)) and "." not in whole:
        return f"{grouped} ponto {decimals}"
    return written  # a comma decimal (`2,5`) is read right already; groups that disagree (`1,234.567`) are not guessed


def _numbers_as_said(text: str) -> str:
    return _NUMBER.sub(_number_as_said, text)


# A time as a whole token: `15h30` is not "quinze agá trinta". Minutes are two digits, 00 to 59, `min` optional.
_TIME = re.compile(rf"{_NUMBER_START}(\d{{1,2}})h(?:([0-5]\d)(?:min)?)?(?!\w)")
# The voice reads a digit before "hora" as masculine ("um hora", "dois horas"), so the feminine hours are written.
_FEMININE_HOURS = {0: "zero hora", 1: "uma hora", 2: "duas horas", 21: "vinte e uma horas", 22: "vinte e duas horas"}


def _time_said(hour: int, minutes: int = 0, seconds: int = 0) -> str:
    """The one wording of a time, whichever way it was written: "15 horas e 30 minutos", and with seconds "15 horas,
    30 minutos e 45 segundos", as a person lists three things."""
    said = [_FEMININE_HOURS.get(hour, f"{hour} horas")]
    if minutes:
        said.append(f"{minutes} {'minuto' if minutes == 1 else 'minutos'}")
    if seconds:
        said.append(f"{seconds} {'segundo' if seconds == 1 else 'segundos'}")
    return said[0] if len(said) == 1 else f"{', '.join(said[:-1])} e {said[-1]}"


def _time_in_words(match: re.Match) -> str:
    hour = int(match.group(1))
    if hour > 23:
        return match.group()
    return _time_said(hour, int(match.group(2) or 0))


def _times_to_words(text: str) -> str:
    return _TIME.sub(_time_in_words, text)


# A time written with a colon: `15:30` is not "quinze, trinta". Two digits of minutes and of seconds, so a ratio
# (`16:9`, `2:1`) is left as written, and nothing glued on either side (`a15:30`, `15:300`, `1:2:3:4`). `AM` or `PM`
# after it, in any capitalisation, with or without dots, turns it into the 24-hour clock and is not said.
_CLOCK = (r"(?P<hour>\d{1,2}):(?P<minute>[0-5]\d)(?::(?P<second>[0-5]\d))?"
          r"(?: ?(?P<meridiem>[aApP](?P<dot>\.?)[mM](?P=dot)))?")
_CLOCK_TIME = re.compile(rf"(?<![\w:.,]){_CLOCK}(?![\w:]|[.,]\d)")


def _clock_said(match: re.Match) -> str | None:
    """What a `_CLOCK` match says, or None when it is no time of day (`24:00`, `13:30 PM`)."""
    hour = int(match["hour"])
    if match["meridiem"]:
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + (12 if match["meridiem"][0] in "pP" else 0)
    if hour > 23:
        return None
    said = _time_said(hour, int(match["minute"]), int(match["second"] or 0))
    rest = match.string[match.end():match.end() + 2]
    if match["dot"] and (not rest or rest[0] == " " and (rest[1:].isupper() or rest[1:].isdigit())):
        said += "."  # the last dot of `p.m.` also ended the sentence
    return said


def _clock_times_to_words(text: str) -> str:
    return _CLOCK_TIME.sub(lambda m: _clock_said(m) or m.group(), text)


# -- a date -----------------------------------------------------------------------------------------------------------
# `05/01/2027` is not "zero cinco zero um dois mil e vinte e sete": day, month by its name, year. Day and month first in
# the Brazilian order, or the American one when only it is a real date (`12/25/2026`), or year first the ISO way, with
# `/`, `-` or `.`, the same one twice, and always a four-digit year. A time after it is said after "às". Nothing may be
# glued on either side, so a file name (`2026-12-23-design.md`) and a day and month alone (`24/7`) are left as written.
# It runs before the colon-time rule, which would take its time from it, and before the number rule, which would read
# `05.01.2027` as a version.
_MONTHS = ("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
           "novembro", "dezembro")
_DATE = re.compile(
    r"(?<![\w./:,-])(?P<date>"
    r"(?P<one>\d{1,2})(?P<sep>[/.-])(?P<two>\d{1,2})(?P=sep)(?P<year>[1-9]\d{3})"
    r"|(?P<iso_year>[1-9]\d{3})(?P<iso_sep>[/.-])(?P<iso_month>\d{1,2})(?P=iso_sep)(?P<iso_day>\d{1,2}))"
    rf"(?:[ T]{_CLOCK})?(?![\w/-]|[.,:]\d)")


def _is_real_date(day: int, month: int, year: int) -> bool:
    if not 1 <= month <= 12:
        return False
    leap = year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)
    return 1 <= day <= (31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)[month - 1]


def _date_in_words(match: re.Match) -> str:
    if match["year"]:
        year, one, two = int(match["year"]), int(match["one"]), int(match["two"])
        day, month = (one, two) if _is_real_date(one, two, year) else (two, one)
    else:
        year, month, day = int(match["iso_year"]), int(match["iso_month"]), int(match["iso_day"])
    if not _is_real_date(day, month, year):
        return match.group()
    said = f"{'1º' if day == 1 else day} de {_MONTHS[month - 1]} de {year}"  # the voice reads `1º` as "primeiro"
    if match["hour"] is None:
        return said
    clock = _clock_said(match)
    if clock is None:  # `2026-12-23 25:00`: the date is said and the rest left as it was written
        return said + match.string[match.end("date"):match.end()]
    return f"{said} {'à' if clock.startswith(('zero hora', 'uma hora')) else 'às'} {clock}"


def _dates_to_words(text: str) -> str:
    return _DATE.sub(_date_in_words, text)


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
    _amounts_to_words,
    _dates_to_words,
    _clock_times_to_words,
    _sizes_to_words,
    _numbers_as_said,
    _times_to_words,
    dashes_as_breaths,  # the three below run last: they put words and commas around what the rules above have read
    quotations_in_words,
    parentheses_in_words,
    _nothing_to_say,
)


def clean(text: str) -> str:
    """One piece of text in, the same text without what is not read; "" when nothing is left to say."""
    for step in _STEPS:
        text = step(text)
    return text

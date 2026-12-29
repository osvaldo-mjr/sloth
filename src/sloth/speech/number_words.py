"""Writes the numbers of a Portuguese text out in words, for a voice that reads digits as spelled and gets them wrong.

It is no step of the cleaning (`rules.py`), whose voice reads plain digits right: the engine that needs words asks for
them. So it finds a text already cleaned, with money, dates and times said, and only the digits left to say. A number
glued to a letter (`v2`, `3D`, `1º`) is a name or an ordinal and not a count, and is left as it was written.
"""

import re

# A whole token that holds a digit, letters included, so one glued to a letter is seen whole and left whole. The
# separators belong to it only before a digit: a comma or a period that ends a phrase stays outside.
_TOKEN = re.compile(r"(?<!\w)(?=\w*[0-9])(?P<number>\w+(?:[.,][0-9]\w*)*)(?P<percent>\s?%)?")
_NUMBER = re.compile(r"[0-9]+(?:[.,][0-9]+)*")
_GROUPED = re.compile(r"[1-9][0-9]{0,2}(?:\.[0-9]{3})+(?:,[0-9]+)?")  # `1.250` and `1.250,75`
_MARK = re.compile(r"([.,])")
_MARK_WORDS = {",": "vírgula", ".": "ponto"}
_NEXT_WORD = re.compile(r"\s+(\w+)")

# The nouns a number agrees with in the feminine. A list and not a rule on endings: "dias" and "problemas" end as
# "horas" does and are masculine.
_FEMININE_NOUNS = frozenset({
    "hora", "horas", "semana", "semanas", "vez", "vezes", "pessoa", "pessoas", "página", "páginas", "linha", "linhas",
    "palavra", "palavras", "licença", "licenças", "vírgula", "vírgulas"})

_UNITS = ("zero", "um", "dois", "três", "quatro", "cinco", "seis", "sete", "oito", "nove", "dez", "onze", "doze",
          "treze", "catorze", "quinze", "dezesseis", "dezessete", "dezoito", "dezenove")
_FEMININE_UNITS = {1: "uma", 2: "duas"}
_TENS = ("", "", "vinte", "trinta", "quarenta", "cinquenta", "sessenta", "setenta", "oitenta", "noventa")
_HUNDREDS = ("", "cento", "duzentos", "trezentos", "quatrocentos", "quinhentos", "seiscentos", "setecentos",
             "oitocentos", "novecentos")
_SCALES = ((10**9, "bilhão", "bilhões"), (10**6, "milhão", "milhões"))
_MOST_DIGITS = 12  # the billions; a longer run of digits is a code, said digit by digit


def numbers_in_words(text: str) -> str:
    """`text` with every number in Brazilian Portuguese words, and everything else as it was."""
    def said(match: re.Match) -> str:
        written = match["number"]
        if not _NUMBER.fullmatch(written):
            return match.group()
        if match["percent"]:
            return f"{_number(written, feminine=False)} por cento"
        following = _NEXT_WORD.match(text, match.end())
        return _number(written, feminine=following is not None and following[1].lower() in _FEMININE_NOUNS)
    return _TOKEN.sub(said, text)


def _number(written: str, feminine: bool) -> str:
    """A number with its separators: thousands are joined, a comma is said "vírgula" and any other dot "ponto"."""
    if _GROUPED.fullmatch(written):
        written = written.replace(".", "")
    whole, *rest = _MARK.split(written)
    words = [_whole(whole, feminine)]
    for mark, digits in zip(rest[::2], rest[1::2]):
        words += [_MARK_WORDS[mark], _after_mark(digits)]
    return " ".join(words)


def _whole(digits: str, feminine: bool) -> str:
    if len(digits) > _MOST_DIGITS or (len(digits) > 1 and digits[0] == "0"):
        return _one_by_one(digits)
    return _count(int(digits), feminine)


def _after_mark(digits: str) -> str:
    """The digits after a comma or a dot: the zeros they start with one by one, and the rest as a number."""
    rest = digits.lstrip("0")
    zeros = _one_by_one(digits[:len(digits) - len(rest)])
    return " ".join(part for part in (zeros, _whole(rest, feminine=False) if rest else "") if part)


def _one_by_one(digits: str) -> str:
    return " ".join(_UNITS[int(digit)] for digit in digits)


def _count(number: int, feminine: bool) -> str:
    """The groups of three with "e" only before the last one said, and only when that one is below a hundred or a
    whole number of hundreds: "mil e quinhentos", "mil duzentos e cinquenta". The millions are nouns, masculine
    whatever is counted; the thousands and the rest agree with it."""
    if number == 0:
        return _UNITS[0]
    groups: list[tuple[int, str]] = []
    for scale, one, many in _SCALES:
        count, number = divmod(number, scale)
        if count:
            groups.append((count, f"{_below_thousand(count, feminine=False)} {one if count == 1 else many}"))
    thousands, units = divmod(number, 1000)
    if thousands:
        groups.append((thousands, "mil" if thousands == 1 else f"{_below_thousand(thousands, feminine)} mil"))
    if units:
        groups.append((units, _below_thousand(units, feminine)))
    *before, (last, words) = groups
    if not before:
        return words
    joint = " e " if last < 100 or last % 100 == 0 else " "
    return " ".join(said for _, said in before) + joint + words


def _below_thousand(number: int, feminine: bool) -> str:
    if number == 100:
        return "cem"
    hundreds, rest = divmod(number, 100)
    tens, units = divmod(rest, 10) if rest >= 20 else (0, rest)
    hundred = _HUNDREDS[hundreds]
    if feminine and hundreds > 1:
        hundred = hundred.removesuffix("os") + "as"
    unit = "" if not units else _FEMININE_UNITS.get(units, _UNITS[units]) if feminine else _UNITS[units]
    return " e ".join(word for word in (hundred, _TENS[tens], unit) if word)

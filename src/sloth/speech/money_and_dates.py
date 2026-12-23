"""Finds an amount of money and a date as they are written, and reads what they say: the currency, the number with its
separators read, the magnitude, the day, the month and the year, and whether a time after a date is a time of day.

It writes no word of any language. Each language's rules call `amounts_said` and `dates_said` with their own words,
so the two languages differ in the words and never in what counts as an amount or a date. A pattern here keeps the
property every pattern of the cleaning has: a long line costs its length and not its length squared.
"""

import re
from collections.abc import Callable
from typing import NamedTuple

# The rules run on collapsed text, so "one space" also covers the no-break space a browser copies, and a number starts
# only where no letter, digit or decimal separator stands before it: a number begins there once.
NUMBER_START = r"(?<![\w.,])"


def _alternatives(written) -> str:
    return "|".join(re.escape(w) for w in sorted(written, key=len, reverse=True))


# -- an amount of money ---------------------------------------------------------------------------------------------

USD, BRL, EUR, GBP = "USD", "BRL", "EUR", "GBP"  # a currency, by its code: each language names it in its own words
SIGN_BEFORE = {"US$": USD, "U$": USD, "$": USD, "USD": USD, "R$": BRL, "BRL": BRL, "€": EUR, "EUR": EUR,
               "£": GBP, "GBP": GBP}
_SIGN_AFTER = {sign: currency for sign, currency in SIGN_BEFORE.items() if sign == "€" or sign.isalpha()}

THOUSAND, MILLION, BILLION, TRILLION = 3, 6, 9, 12  # a magnitude, by its power of ten
_MAGNITUDE_LETTER = {"k": THOUSAND, "K": THOUSAND, "m": MILLION, "M": MILLION, "MM": MILLION,
                     "b": BILLION, "B": BILLION, "T": TRILLION}  # glued to the number: `$9k`, `$2.5M`
_MAGNITUDE_WORD = {  # glued or after one space, in any capitalisation: `$9 mil`, `R$ 3 bi`, `$2.5 Million`
    "mil": THOUSAND, "thousand": THOUSAND,
    **dict.fromkeys(("mi", "mn", "million", "millions", "milhão", "milhões", "milhao", "milhoes"), MILLION),
    **dict.fromkeys(("bi", "bn", "billion", "billions", "bilhão", "bilhões", "bilhao", "bilhoes"), BILLION),
    **dict.fromkeys(("tri", "tn", "trillion", "trillions", "trilhão", "trilhões", "trilhao", "trilhoes"), TRILLION),
}

# Atomic, so a number that turns out not to end a word (`$9,000abc`) is left whole rather than retried shorter.
_AMOUNT_NUMBER = r"(?P<number>(?>\d+(?:[.,]\d+)*))"
_AMOUNT_MAGNITUDE = (rf"(?:(?P<letter>{_alternatives(_MAGNITUDE_LETTER)})"
                     rf"|(?i: ?(?P<word>{_alternatives(_MAGNITUDE_WORD)})))?")
# A sign before its number (`$9,000`, `R$ 9.000,00`), or `€` or a code after it (`50€`, `9,000 USD`). No letter and
# no other `$` touches the sign, so `A$5` and `C$ 10`, which are other dollars, are left as written.
_AMOUNT_SIGN_FIRST = re.compile(
    rf"(?<![\w$])(?P<sign>{_alternatives(SIGN_BEFORE)}) ?{_AMOUNT_NUMBER}{_AMOUNT_MAGNITUDE}(?!\w)")
_AMOUNT_SIGN_LAST = re.compile(
    rf"{NUMBER_START}{_AMOUNT_NUMBER}{_AMOUNT_MAGNITUDE} ?(?P<sign>{_alternatives(_SIGN_AFTER)})(?!\w)")
_SEPARATOR = re.compile(r"[.,]")
MOST_DIGITS = 15  # a longer number is no amount or count anybody says, and is left as it was written


def thousands_digits(written: str) -> str | None:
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
        digits = thousands_digits(whole)
        if digits is None or (decimal_mark and decimal_mark in whole):
            return None
    return (int(digits), decimals) if len(digits) <= MOST_DIGITS else None


class Amount(NamedTuple):
    whole: int
    currency: str  # USD, BRL, EUR or GBP
    magnitude: int | None  # THOUSAND to TRILLION, or None when no magnitude follows the number
    cents: int  # without a magnitude: `$9.5` is 50 cents
    fraction: str  # with one, the decimals are a fraction, and not cents: `$2.50M` is 2 and "5"


def _amount(match: re.Match) -> Amount | None:
    value = _amount_value(match["number"])
    if value is None:
        return None
    whole, decimals = value
    currency = SIGN_BEFORE[match["sign"]]
    if match["letter"] or match["word"]:
        magnitude = _MAGNITUDE_LETTER[match["letter"]] if match["letter"] else _MAGNITUDE_WORD[match["word"].lower()]
        return Amount(whole, currency, magnitude, 0, decimals.rstrip("0"))
    return Amount(whole, currency, None, int(decimals.ljust(2, "0")) if decimals else 0, "")


def amounts_said(text: str, say: Callable[[Amount], str]) -> str:
    """Every amount of money in `text` replaced by what `say` makes of it; one whose number does not read is left."""
    def said(match: re.Match) -> str:
        amount = _amount(match)
        return match.group() if amount is None else say(amount)
    return _AMOUNT_SIGN_LAST.sub(said, _AMOUNT_SIGN_FIRST.sub(said, text))


# -- a time of day, written with a colon ----------------------------------------------------------------------------
# Two digits of minutes and of seconds, so a ratio (`16:9`, `2:1`) is no time. `AM` or `PM` after it, in any
# capitalisation, with or without dots, turns it into the 24-hour clock.
CLOCK = (r"(?P<hour>\d{1,2}):(?P<minute>[0-5]\d)(?::(?P<second>[0-5]\d))?"
         r"(?: ?(?P<meridiem>[aApP](?P<dot>\.?)[mM](?P=dot)))?")


def clock_value(match: re.Match) -> tuple[int, int, int] | None:
    """The hour on the 24-hour clock, the minutes and the seconds of a `CLOCK` match, or None when it is no time of
    day (`24:00`, `13:30 PM`)."""
    hour = int(match["hour"])
    if match["meridiem"]:
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + (12 if match["meridiem"][0] in "pP" else 0)
    if hour > 23:
        return None
    return hour, int(match["minute"]), int(match["second"] or 0)


# -- a date -----------------------------------------------------------------------------------------------------------
# Day and month first in either order, or year first the ISO way, with `/`, `-` or `.`, the same one twice, and always
# a four-digit year. A time may follow it. Nothing may be glued on either side, so a file name (`2026-12-23-design.md`)
# and a day and month alone (`24/7`) are no date.
_DATE = re.compile(
    r"(?<![\w./:,-])(?P<date>"
    r"(?P<one>\d{1,2})(?P<sep>[/.-])(?P<two>\d{1,2})(?P=sep)(?P<year>[1-9]\d{3})"
    r"|(?P<iso_year>[1-9]\d{3})(?P<iso_sep>[/.-])(?P<iso_month>\d{1,2})(?P=iso_sep)(?P<iso_day>\d{1,2}))"
    rf"(?:[ T]{CLOCK})?(?![\w/-]|[.,:]\d)")


def _is_real_date(day: int, month: int, year: int) -> bool:
    if not 1 <= month <= 12:
        return False
    leap = year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)
    return 1 <= day <= (31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)[month - 1]


def _day_month_year(match: re.Match, day_first: bool) -> tuple[int, int, int] | None:
    """`day_first` is the order a language reads `05/01/2027` in; the other order is taken only when the first is no
    real date (`12/25/2026` day first, `25/12/2026` month first)."""
    if match["year"]:
        year, one, two = int(match["year"]), int(match["one"]), int(match["two"])
        preferred, other = ((one, two), (two, one)) if day_first else ((two, one), (one, two))
        day, month = preferred if _is_real_date(*preferred, year) else other
    else:
        year, month, day = int(match["iso_year"]), int(match["iso_month"]), int(match["iso_day"])
    return (day, month, year) if _is_real_date(day, month, year) else None


def dates_said(text: str, say_date: Callable[[int, int, int], str], say_clock: Callable[[re.Match], str | None], *,
               day_first: bool) -> str:
    """Every date in `text` replaced by `say_date(day, month, year)`, and a time after it by `say_clock` of the match,
    put after the date with a space. `say_clock` returns None when the time is no time of day (`2026-12-23 25:00`):
    the date is said and the rest left as it was written. An impossible date is left whole. `day_first` is the order
    the language reads `05/01/2027` in."""
    def said(match: re.Match) -> str:
        date = _day_month_year(match, day_first)
        if date is None:
            return match.group()
        spoken = say_date(*date)
        if match["hour"] is None:
            return spoken
        clock = say_clock(match)
        return spoken + match.string[match.end("date"):match.end()] if clock is None else f"{spoken} {clock}"
    return _DATE.sub(said, text)

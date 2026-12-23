"""The English words of the cleaning: how an English passage says an amount of money and a date, and the words that
announce an aside and a quotation. What counts as an amount, a date, an aside or a quotation is not decided here: it is
the Portuguese rules' own mechanism, in `money_and_dates.py` and `asides.py`, given these words.

The number of an amount is left in plain digits, because the English phonemizer reads them right at every size: on
2026-12-23 it read `9000 dollars` as "nine thousand dollars", `1234567 dollars` as "one million two hundred thirty four
thousand five hundred sixty seven dollars" and `2.5 million dollars` as "two point five million dollars".
"""

import re
from typing import NamedTuple

from sloth.speech.money_and_dates import (BILLION, BRL, EUR, GBP, MILLION, THOUSAND, TRILLION, USD, Amount,
                                          amounts_said, clock_value, dates_said)

OPEN_PARENTHESIS, CLOSE_PARENTHESIS = "open parenthesis", "close parenthesis"
QUOTE, END_QUOTE = "quote", "end quote"


class _Currency(NamedTuple):
    one: str
    many: str
    cent: str  # a hundredth of it
    cents: str


_CURRENCIES = {USD: _Currency("dollar", "dollars", "cent", "cents"), EUR: _Currency("euro", "euros", "cent", "cents"),
               GBP: _Currency("pound", "pounds", "penny", "pence"),
               BRL: _Currency("real", "reais", "centavo", "centavos")}
_MAGNITUDES = {THOUSAND: "thousand", MILLION: "million", BILLION: "billion", TRILLION: "trillion"}
_MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
           "November", "December")


def _amount_in_words(amount: Amount) -> str:
    """`$9,000.50` is "9000 dollars and 50 cents"; with a magnitude the decimals are a fraction written the English way
    and the currency is always plural: `$2.5M` is "2.5 million dollars", `$1M` "1 million dollars"."""
    currency = _CURRENCIES[amount.currency]
    if amount.magnitude:
        number = f"{amount.whole}.{amount.fraction}" if amount.fraction else str(amount.whole)
        return f"{number} {_MAGNITUDES[amount.magnitude]} {currency.many}"
    said = []
    if amount.whole or not amount.cents:
        said.append(f"{amount.whole} {currency.one if amount.whole == 1 else currency.many}")
    if amount.cents:
        said.append(f"{amount.cents} {currency.cent if amount.cents == 1 else currency.cents}")
    return " and ".join(said)


def amounts_to_words(text: str) -> str:
    return amounts_said(text, _amount_in_words)


def _date_said(day: int, month: int, year: int) -> str:
    return f"{_MONTHS[month - 1]} {day}, {year}"


def _clock_after_date(match: re.Match) -> str | None:
    """A time after a date stays as it was written, after "at": the phonemizer reads `15:30` and `3:30 PM` in a way a
    listener follows (measured 2026-12-23). None for one that is no time of day, which is then left as written."""
    return None if clock_value(match) is None else "at " + match.string[match.start("hour"):match.end()]


def dates_to_words(text: str) -> str:
    """Month first, the American way, and day first only when that alone is a real date: `25/12/2026`."""
    return dates_said(text, _date_said, _clock_after_date, day_first=False)

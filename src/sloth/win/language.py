"""The language of what the program shows a person: Portuguese when the user's Windows display language is Portuguese,
from any country, and English for every other language. `SLOTH_LANG` set to `pt` or `en` overrides it, which is how
the other language is tried on a computer that has only one; any other value is ignored.

The display language is the user's UI language (`GetUserDefaultUILanguage`), not the regional format: a person who
reads Windows in English but writes dates the Brazilian way sees English.
"""

from __future__ import annotations

import ctypes
import functools
import os
from collections.abc import Callable, Mapping

PORTUGUESE, ENGLISH = "pt", "en"
LANGUAGES = (PORTUGUESE, ENGLISH)
OVERRIDE = "SLOTH_LANG"
_LANG_PORTUGUESE = 0x16  # the primary language id of Portuguese: the low 10 bits of a LANGID
_PRIMARY_MASK = 0x3FF


@functools.cache
def _user_ui_language() -> int:
    """Read once: the display language changes only when the person signs out and in again."""
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.GetUserDefaultUILanguage.argtypes = []
    kernel32.GetUserDefaultUILanguage.restype = ctypes.c_ushort  # LANGID
    return kernel32.GetUserDefaultUILanguage()


def current(environ: Mapping[str, str] | None = None, ui_language: Callable[[], int] | None = None) -> str:
    """`"pt"` or `"en"`. The environment is read at every call; the display language once per process."""
    environ = os.environ if environ is None else environ
    chosen = environ.get(OVERRIDE, "").strip().lower()
    if chosen in LANGUAGES:
        return chosen
    try:
        langid = (ui_language or _user_ui_language)()
    except (OSError, AttributeError):
        return ENGLISH
    return PORTUGUESE if langid & _PRIMARY_MASK == _LANG_PORTUGUESE else ENGLISH

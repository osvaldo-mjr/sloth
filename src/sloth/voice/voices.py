"""Which voice reads a segment of each language, and the language the phonemizer reads it in.

Kokoro names a voice by its language: its first letter is "p" for Portuguese, "a" for American English and "b" for
British. So the Portuguese voice is read with the `language` setting, and an English voice with the English its own
name says.
"""

from dataclasses import dataclass

PORTUGUESE_INITIALS = "p"
ENGLISH_INITIALS = "ab"


@dataclass(frozen=True, slots=True)
class Voice:
    name: str  # the voice's name in the voices file
    language: str  # the phonemizer's language: "pt-br", "en-us", "en-gb"


def english_language(voice: str) -> str:
    """British English for a British voice (`b…`), American for any other."""
    return "en-gb" if voice.startswith("b") else "en-us"


def voices_for(portuguese: str, language: str, english: str) -> dict[str, Voice]:
    """The voice of each segment language, `"pt"` and `"en"`. With no English voice (`""`) an English segment is read
    by the Portuguese voice, as everything was before English was read."""
    voice = Voice(portuguese, language)
    return {"pt": voice, "en": Voice(english, english_language(english)) if english else voice}

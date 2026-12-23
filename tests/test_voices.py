"""Which voice and which phonemizer language read a segment of each language."""

import pytest

from sloth.voice.voices import ENGLISH_INITIALS, PORTUGUESE_INITIALS, Voice, english_language, voices_for


@pytest.mark.parametrize("voice, language", [("bf_emma", "en-gb"), ("bm_george", "en-gb"), ("af_heart", "en-us"),
                                             ("am_adam", "en-us"), ("zz_unknown", "en-us")])
def test_a_british_voice_is_read_as_british_english_and_any_other_as_american(voice, language):
    assert english_language(voice) == language


def test_each_language_gets_its_voice_and_the_portuguese_one_keeps_the_language_setting():
    assert voices_for("pf_dora", "pt-br", "bf_emma") == {"pt": Voice("pf_dora", "pt-br"), "en": Voice("bf_emma", "en-gb")}
    assert voices_for("pm_alex", "pt-pt", "af_heart") == {"pt": Voice("pm_alex", "pt-pt"),
                                                          "en": Voice("af_heart", "en-us")}


def test_without_an_english_voice_an_english_segment_is_read_by_the_portuguese_one():
    assert voices_for("pf_dora", "pt-br", "") == {"pt": Voice("pf_dora", "pt-br"), "en": Voice("pf_dora", "pt-br")}


def test_the_initials_are_the_first_letters_of_each_languages_voices():
    assert PORTUGUESE_INITIALS == "p" and ENGLISH_INITIALS == "ab"

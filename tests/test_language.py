"""Choosing the language of what a person sees, with the environment and the Windows display language passed in."""

import pytest

from sloth.win import language


def ui(langid):
    return lambda: langid


@pytest.mark.parametrize("langid", [0x0416, 0x0816])  # Portuguese (Brazil), Portuguese (Portugal)
def test_a_portuguese_display_language_of_any_country_is_portuguese(langid):
    assert language.current(environ={}, ui_language=ui(langid)) == "pt"


@pytest.mark.parametrize("langid", [0x0409, 0x0809, 0x040C, 0x0C0A, 0x0407])  # en-US, en-GB, fr-FR, es-ES, de-DE
def test_any_other_display_language_is_english(langid):
    assert language.current(environ={}, ui_language=ui(langid)) == "en"


@pytest.mark.parametrize("value, expected", [("pt", "pt"), ("en", "en"), (" EN ", "en"), ("Pt", "pt")])
def test_sloth_lang_overrides_the_display_language(value, expected):
    other = 0x0409 if expected == "pt" else 0x0416
    assert language.current(environ={"SLOTH_LANG": value}, ui_language=ui(other)) == expected


@pytest.mark.parametrize("value", ["fr", "", "portuguese", "pt-BR"])
def test_any_other_sloth_lang_value_is_ignored(value):
    assert language.current(environ={"SLOTH_LANG": value}, ui_language=ui(0x0416)) == "pt"
    assert language.current(environ={"SLOTH_LANG": value}, ui_language=ui(0x0409)) == "en"


def test_a_display_language_that_cannot_be_read_is_english():
    def broken():
        raise OSError("no kernel32")

    assert language.current(environ={}, ui_language=broken) == "en"


def test_the_environment_is_read_at_each_call(monkeypatch):
    monkeypatch.setenv("SLOTH_LANG", "en")
    assert language.current(ui_language=ui(0x0416)) == "en"
    monkeypatch.setenv("SLOTH_LANG", "pt")
    assert language.current(ui_language=ui(0x0409)) == "pt"


def test_the_real_display_language_gives_one_of_the_two():
    assert language.LANGUAGES == ("pt", "en")
    assert language.current(environ={}) in language.LANGUAGES

"""The sentences a person sees: each in both languages with the same placeholders, and read in the chosen language."""

import re
import string
from pathlib import Path

import pytest

from sloth import texts

SOURCE = Path(__file__).resolve().parents[1] / "src" / "sloth"


def placeholders(sentence):
    return sorted(field for _, field, _, _ in string.Formatter().parse(sentence) if field is not None)


@pytest.mark.parametrize("name", sorted(texts.SENTENCES))
def test_every_sentence_exists_in_both_languages(name):
    both = texts.SENTENCES[name]
    assert isinstance(both.pt, str) and both.pt.strip()
    assert isinstance(both.en, str) and both.en.strip()


@pytest.mark.parametrize("name", sorted(texts.SENTENCES))
def test_both_languages_of_a_sentence_have_the_same_placeholders(name):
    both = texts.SENTENCES[name]
    assert placeholders(both.pt) == placeholders(both.en)


@pytest.mark.parametrize("name", sorted(texts.SENTENCES))
def test_the_english_sentences_are_plain_english(name):
    english = texts.SENTENCES[name].en
    assert not re.search(r"[ãõçáéíóúâêôà]", english, re.IGNORECASE), english


def test_a_sentence_given_in_one_language_only_cannot_be_written():
    with pytest.raises(TypeError):
        texts.Both(pt="Só português")


def test_a_name_is_read_in_the_language_sloth_lang_chooses(monkeypatch):
    monkeypatch.setenv("SLOTH_LANG", "en")
    assert texts.MENU_QUIT == "Quit" and texts.NO_GPU == "I could not use the graphics card"
    monkeypatch.setenv("SLOTH_LANG", "pt")
    assert texts.MENU_QUIT == "Sair" and texts.NO_GPU == "Não consegui usar a placa de vídeo"


def test_in_language_gives_one_language_alone():
    assert texts.in_language("en").MENU_SPEED == "Speed"
    assert texts.in_language("pt").MENU_SPEED == "Velocidade"


def test_a_name_that_is_not_a_sentence_is_an_attribute_error():
    with pytest.raises(AttributeError):
        texts.NOT_A_SENTENCE  # noqa: B018


def test_every_name_the_program_reads_is_a_sentence():
    used = set()
    for path in SOURCE.rglob("*.py"):
        used |= set(re.findall(r"\btexts\.([A-Z][A-Z0-9_]*)\b", path.read_text(encoding="utf-8")))
    assert used and used <= set(texts.SENTENCES), sorted(used - set(texts.SENTENCES))

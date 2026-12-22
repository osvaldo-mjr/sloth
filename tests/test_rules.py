"""Pins what `clean` leaves of one piece of text: one assertion per case a listener would notice."""

import pytest

from sloth.speech.rules import clean


def test_emoji_and_what_travels_with_them_are_not_read():
    assert clean("Feito ✅ O leitor") == "Feito O leitor"
    assert clean("aperte o atalho 🎉") == "aperte o atalho"
    assert clean("👨‍👩‍👧 família 🇧🇷 ok 👍🏽") == "família ok"
    assert clean("1️⃣ primeiro") == "1 primeiro"
    assert clean("⚠️ Atenção") == "Atenção"


def test_a_text_symbol_drawn_as_an_emoji_goes_whole():
    # ℹ and ‼ are text symbols; the selector after them draws them as emoji, and as emoji they go, base and all.
    assert clean("ℹ️ Dica: use o atalho") == "Dica: use o atalho"
    assert clean("Pronto‼️ Agora") == "Pronto Agora"
    assert clean("Sério⁉️") == "Sério"
    assert clean("Pronto‼ Agora") == "Pronto‼ Agora"  # without the selector it is punctuation the author wrote
    assert clean("A ↔️ B") == "A, B"  # an arrow drawn as an emoji is still an arrow


def test_a_removed_emoji_leaves_no_gap_before_punctuation_or_an_emphasis_marker():
    assert clean("Pronto ✅.") == "Pronto."
    assert clean("Feito 🎉, e agora") == "Feito, e agora"
    assert clean("*Feito ✅*") == "Feito"
    assert clean("(veja 👇)") == "(veja)"
    assert clean("Feito✅O") == "Feito O"  # glued between two words, it still separates them
    assert clean("a . b") == "a . b"  # spacing the author wrote is left as written


def test_markdown_leftovers():
    assert clean("**negrito** e `código` e _itálico_ e ~~riscado~~") == "negrito e código e itálico e riscado"
    assert clean("## Título") == "Título"
    assert clean("[kokoro-onnx](https://github.com/x/y) e ![logo](a.png)") == "kokoro-onnx e logo"


def test_emphasis_never_spans_its_own_marker():
    # What keeps the rule linear on a line full of openers, and what it costs.
    assert clean("**2*3 é seis** e *1 + 1*") == "2*3 é seis e 1 + 1"
    assert clean("_snake_case_") == "_snake_case_"


def test_a_bare_address_is_read_by_its_host():
    assert clean("veja https://www.github.com/x/y/releases agora") == "veja link github.com agora"


def test_arrows_become_commas():
    assert clean("A → B => C") == "A, B, C"


def test_symbols_inside_words_and_maths_stay():
    assert clean("snake_case, C# e 2*3") == "snake_case, C# e 2*3"
    assert clean("2**3 + 2**4") == "2**3 + 2**4"
    assert clean("`x**2` ou `x**3`") == "x**2 ou x**3"


@pytest.mark.parametrize("written, spoken", [
    ("2 GB", "2 gigabaites"), ("16GB", "16 gigabaites"), ("1 GB", "1 gigabaite"), ("1,5 GB", "1,5 gigabaites"),
    ("1.7 GB", "1.7 gigabaites"), ("1,0 GB", "1,0 gigabaites"), ("512 KB", "512 quilobaites"),
    ("64 kB", "64 quilobaites"), ("1 MB", "1 megabaite"), ("300 MB", "300 megabaites"), ("2 TB", "2 terabaites"),
    ("1.000 GB", "1.000 gigabaites"), ("2\u00a0GB", "2 gigabaites"), ("**2 GB**", "2 gigabaites"),
    ("cerca de 2 GB livres.", "cerca de 2 gigabaites livres."), ("6 GB, 8 GB e 12GB", "6 gigabaites, 8 gigabaites e 12 gigabaites"),
])
def test_a_size_after_a_number_is_said_as_a_word(written, spoken):
    assert clean(written) == spoken


@pytest.mark.parametrize("text", ["GB", "o GB é a unidade", "2 GBs", "2 gb", "x2 GB", "2GBit",
                                  "v1.2.3 GB", "2 Gb"])
def test_a_size_without_a_number_before_it_is_left_alone(text):
    assert clean(text) == text


@pytest.mark.parametrize("written, spoken", [
    ("15h30", "15 horas e 30 minutos"), ("15h", "15 horas"), ("15h00", "15 horas"), ("8h05", "8 horas e 5 minutos"),
    ("9h01", "9 horas e 1 minuto"), ("15h30min", "15 horas e 30 minutos"), ("08h", "8 horas"),
    ("1h", "uma hora"), ("1h15", "uma hora e 15 minutos"), ("2h", "duas horas"), ("21h", "vinte e uma horas"),
    ("22h10", "vinte e duas horas e 10 minutos"), ("0h30", "zero hora e 30 minutos"), ("23h59", "23 horas e 59 minutos"),
    ("às 15h30, na sala 2.", "às 15 horas e 30 minutos, na sala 2."), ("das 9h às 18h", "das 9 horas às 18 horas"),
    ("9h-18h", "9 horas-18 horas"),
])
def test_a_time_is_said_in_hours_and_minutes(written, spoken):
    assert clean(written) == spoken


@pytest.mark.parametrize("text", ["15horas", "3h2", "H2O", "25h", "10h75", "h30", "15H30", "1.5h", "15h30m", "abc15h"])
def test_what_only_looks_like_a_time_is_left_alone(text):
    assert clean(text) == text


def test_what_has_nothing_to_say_is_empty():
    assert clean("-----") == ""
    assert clean("=====") == ""
    assert clean("✅") == ""
    assert clean("") == ""


def test_zero_width_and_spacing():
    assert clean("a\u200bb\u00a0 c") == "ab c"

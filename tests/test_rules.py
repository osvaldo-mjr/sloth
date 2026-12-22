"""Pins what `clean` leaves of one piece of text: one assertion per case a listener would notice."""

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
    assert clean("1,7 GB às 15h30") == "1,7 GB às 15h30"
    assert clean("2**3 + 2**4") == "2**3 + 2**4"
    assert clean("`x**2` ou `x**3`") == "x**2 ou x**3"


def test_what_has_nothing_to_say_is_empty():
    assert clean("-----") == ""
    assert clean("=====") == ""
    assert clean("✅") == ""
    assert clean("") == ""


def test_zero_width_and_spacing():
    assert clean("a\u200bb\u00a0 c") == "ab c"

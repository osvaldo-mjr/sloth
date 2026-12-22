from sloth.speech.rules import clean


def test_emoji_and_what_travels_with_them_are_not_read():
    assert clean("Feito ✅ O leitor") == "Feito O leitor"
    assert clean("aperte o atalho 🎉") == "aperte o atalho"
    assert clean("👨‍👩‍👧 família 🇧🇷 ok 👍🏽") == "família ok"
    assert clean("1️⃣ primeiro") == "1 primeiro"
    assert clean("⚠️ Atenção") == "Atenção"


def test_markdown_leftovers():
    assert clean("**negrito** e `código` e _itálico_ e ~~riscado~~") == "negrito e código e itálico e riscado"
    assert clean("## Título") == "Título"
    assert clean("[kokoro-onnx](https://github.com/x/y) e ![logo](a.png)") == "kokoro-onnx e logo"


def test_a_bare_address_is_read_by_its_host():
    assert clean("veja https://www.github.com/x/y/releases agora") == "veja link github.com agora"


def test_arrows_become_commas():
    assert clean("A → B => C") == "A, B, C"


def test_symbols_inside_words_and_maths_stay():
    assert clean("snake_case, C# e 2*3") == "snake_case, C# e 2*3"
    assert clean("1,7 GB às 15h30") == "1,7 GB às 15h30"


def test_what_has_nothing_to_say_is_empty():
    assert clean("-----") == ""
    assert clean("=====") == ""
    assert clean("✅") == ""
    assert clean("") == ""


def test_zero_width_and_spacing():
    assert clean("a\u200bb\u00a0 c") == "ab c"

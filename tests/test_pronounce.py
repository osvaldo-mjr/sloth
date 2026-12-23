"""Pins how the pronunciation table is read from its file and applied to a sentence."""

from sloth.speech.pronounce import apply_pronunciations, builtin_pronunciations, parse_pronunciations


def test_parse():
    assert parse_pronunciations("# siglas\nRAM = ram\n\nGPU=gê pê u\nRAM = rame\nsem sinal\n") == {"RAM": "rame", "GPU": "gê pê u"}


def test_whole_words_case_sensitive_longest_first():
    table = {"RAM": "ram", "RAM DDR5": "ram dê dê erre cinco"}
    assert apply_pronunciations("memória RAM, PROGRAMA, ram, RAM DDR5 e RAM.", table) == "memória ram, PROGRAMA, ram, ram dê dê erre cinco e ram."


def test_builtin_file_parses_and_teaches_ram():
    assert "RAM" in builtin_pronunciations()


def test_builtin_file_teaches_the_card_maker_and_the_byte_words():
    table = builtin_pronunciations()
    assert {word: table[word] for word in ("NVIDIA", "Nvidia", "nvidia")} == dict.fromkeys(("NVIDIA", "Nvidia", "nvidia"), "envídia")
    expected = {"byte": "baite", "kilobyte": "quilobaite", "quilobyte": "quilobaite", "megabyte": "megabaite",
                "gigabyte": "gigabaite", "terabyte": "terabaite"}
    expected |= {written + "s": spoken + "s" for written, spoken in expected.items()}
    assert {word: table.get(word) for word in expected} == expected
    assert table["RAM"] == "ram"


def test_the_byte_words_are_taught_as_whole_words():
    table = builtin_pronunciations()
    assert apply_pronunciations("um byte, 2 bytes e 1 gigabyte numa placa NVIDIA", table) == \
        "um baite, 2 baites e 1 gigabaite numa placa envídia"
    assert apply_pronunciations("bytecode e Bytes", table) == "bytecode e Bytes"


def test_builtin_file_teaches_github_and_ctrl():
    table = builtin_pronunciations()
    assert {word: table.get(word) for word in ("GitHub", "Github", "github")} == dict.fromkeys(("GitHub", "Github", "github"), "guit râb")
    assert {word: table.get(word) for word in ("Ctrl", "CTRL", "ctrl")} == dict.fromkeys(("Ctrl", "CTRL", "ctrl"), "contrôu")


def test_ctrl_is_found_inside_a_shortcut():
    assert apply_pronunciations("Ctrl+Shift+A", builtin_pronunciations()) == "contrôu+Shift+A"
    assert apply_pronunciations("o Ctrlx e no github.", builtin_pronunciations()) == "o Ctrlx e no guit râb."

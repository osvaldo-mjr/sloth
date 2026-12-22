"""Pins how the pronunciation table is read from its file and applied to a sentence."""

from sloth.speech.pronounce import apply_pronunciations, builtin_pronunciations, parse_pronunciations


def test_parse():
    assert parse_pronunciations("# siglas\nRAM = ram\n\nGPU=gê pê u\nRAM = rame\nsem sinal\n") == {"RAM": "rame", "GPU": "gê pê u"}


def test_whole_words_case_sensitive_longest_first():
    table = {"RAM": "ram", "RAM DDR5": "ram dê dê erre cinco"}
    assert apply_pronunciations("memória RAM, PROGRAMA, ram, RAM DDR5 e RAM.", table) == "memória ram, PROGRAMA, ram, ram dê dê erre cinco e ram."


def test_builtin_file_parses_and_teaches_ram():
    assert "RAM" in builtin_pronunciations()

"""Pins how the pronunciation table is read from its file, when two written forms are the same word, and how it is
applied to a sentence."""

import time
from pathlib import Path

from sloth.speech import prepare
from sloth.speech.pronounce import (apply_pronunciations, builtin_pronunciations, merge_pronunciations,
                                    parse_pronunciations, word_key)


def test_parse():
    assert parse_pronunciations("# siglas\nRAM = ram\n\nGPU=gê pê u\nRAM = rame\nsem sinal\n") == {"RAM": "rame", "GPU": "gê pê u"}


def test_whole_words_case_sensitive_longest_first():
    table = {"RAM": "ram", "RAM DDR5": "ram dê dê erre cinco"}
    assert apply_pronunciations("memória RAM, PROGRAMA, ram, RAM DDR5 e RAM.", table) == "memória ram, PROGRAMA, ram, ram dê dê erre cinco e ram."


def test_builtin_file_parses_and_teaches_ram():
    assert "RAM" in builtin_pronunciations()


def test_builtin_file_teaches_the_card_maker_and_the_byte_words():
    table = builtin_pronunciations()
    assert [apply_pronunciations(word, table) for word in ("NVIDIA", "Nvidia", "nvidia")] == ["envídia"] * 3
    expected = {"byte": "baite", "kilobyte": "quilobaite", "quilobyte": "quilobaite", "megabyte": "megabaite",
                "gigabyte": "gigabaite", "terabyte": "terabaite"}
    expected |= {written + "s": spoken + "s" for written, spoken in expected.items()}
    assert {word: table.get(word) for word in expected} == expected
    assert table["RAM"] == "ram"


def test_builtin_file_writes_each_word_once():
    source = (Path(__file__).resolve().parents[1] / "src" / "sloth" / "data" / "pronuncias.txt").read_text(encoding="utf-8")
    written = [line.split("=", 1)[0].strip() for line in source.splitlines() if "=" in line and not line.startswith("#")]
    assert len(written) == len({word_key(word) for word in written}) == len(builtin_pronunciations())


def test_the_byte_words_are_taught_as_whole_words():
    table = builtin_pronunciations()
    assert apply_pronunciations("um byte, 2 bytes e 1 gigabyte numa placa NVIDIA", table) == \
        "um baite, 2 baites e 1 gigabaite numa placa envídia"
    assert apply_pronunciations("bytecode e Bytes", table) == "bytecode e baites"


def test_builtin_file_teaches_github_and_ctrl():
    table = builtin_pronunciations()
    assert [apply_pronunciations(word, table) for word in ("GitHub", "Github", "github", "GITHUB")] == ["guit râb"] * 4
    assert [apply_pronunciations(word, table) for word in ("Ctrl", "CTRL", "ctrl")] == ["contrôu"] * 3


def test_ctrl_is_found_inside_a_shortcut():
    assert apply_pronunciations("Ctrl+Shift+A", builtin_pronunciations()) == "contrôu+Shift+A"
    assert apply_pronunciations("o Ctrlx e no github.", builtin_pronunciations()) == "o Ctrlx e no guit râb."


def test_a_word_all_in_capitals_is_its_own_key_and_any_other_is_folded():
    assert word_key("NVIDIA") == "NVIDIA" and word_key("RAM DDR5") == "RAM DDR5"
    assert word_key("GitHub") == word_key("github") == word_key("GITHUb") == "github"
    assert word_key("Straße") == word_key("STRASSe")


def test_a_word_all_in_capitals_matches_only_in_capitals():
    assert apply_pronunciations("SE, se, Se e sE.", {"SE": "Sergipe"}) == "Sergipe, se, Se e sE."


def test_any_other_word_matches_in_any_capitalisation():
    table = {"GitHub": "guit râb"}
    assert apply_pronunciations("GitHub Github github GITHUB gitHUB GitHubs", table) == \
        "guit râb guit râb guit râb guit râb guit râb GitHubs"


def test_a_word_in_capitals_wins_over_the_same_letters_in_another_capitalisation():
    table = {"Ram": "rã", "RAM": "ram"}
    assert apply_pronunciations("RAM, Ram e ram", table) == "ram, rã e rã"
    assert apply_pronunciations("RAM, Ram e ram", dict(reversed(table.items()))) == "ram, rã e rã"


def test_longest_first_holds_across_the_two_kinds():
    table = {"ctrl": "contrôu", "Ctrl Shift": "contrôu xifte", "CTRL": "cê tê erre éle"}
    assert apply_pronunciations("ctrl shift, CTRL e CTRL SHIFT", table) == "contrôu xifte, cê tê erre éle e contrôu xifte"


def test_two_lines_of_the_same_word_keep_the_later_one_as_it_was_written():
    assert parse_pronunciations("GitHub = a\ngithub = b\nRAM = r\nram = s\n") == {"github": "b", "RAM": "r", "ram": "s"}


def test_merging_replaces_a_word_by_the_same_word_in_the_later_table():
    shipped = {"GitHub": "guit râb", "RAM": "ram", "Ctrl": "contrôu"}
    merged = merge_pronunciations(shipped, {"github": "guit rab", "ram": "rã"})
    assert merged == {"github": "guit rab", "RAM": "ram", "ram": "rã", "Ctrl": "contrôu"}
    assert shipped == {"GitHub": "guit râb", "RAM": "ram", "Ctrl": "contrôu"}


def test_a_line_of_100000_characters_with_the_shipped_table_is_prepared_in_under_a_second():
    table = builtin_pronunciations()
    for unit in ("Abra o GitHub e use Ctrl. ", "palavra ", "gigabytes "):
        line = (unit * (100_000 // len(unit) + 1))[:100_000]
        began = time.perf_counter()
        assert prepare(None, line, table)
        assert time.perf_counter() - began < 1.0

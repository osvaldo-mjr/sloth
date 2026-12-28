"""Pins how the pronunciation table is read from its file, when two written forms are the same word, and how it is
applied to a sentence."""

import time
from importlib.resources import files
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


def test_builtin_file_teaches_the_english_words_of_everyday_work():
    table = builtin_pronunciations()
    assert apply_pronunciations("O app usa hold e o webhook do staging: verify, application, .gitignore e JSON.", table) == \
        "O éépee usa rold e o webrruque do stéigin: verifai, apliqueichon, .guit-iguinor e djaizon."
    assert apply_pronunciations("Apps, webhooks e applications.", table) == "éépees, webrruques e apliqueichons."


def test_the_shipped_acronyms_are_said_only_in_capitals():
    table = builtin_pronunciations()
    assert apply_pronunciations("O CV, a CLI e o CI.", table) == "O c v, a ci elai e o ciai."
    assert apply_pronunciations("cv, cli, ci, Cli e Ci.", table) == "cv, cli, ci, Cli e Ci."


def test_builtin_file_teaches_software_words_the_portuguese_voice_misreads():
    table = builtin_pronunciations()
    assert apply_pronunciations("O build do backend falhou no git: um bug no header do request.", table) == \
        "O bild do béquend falhou no guit: um bâg no réder do ricuést."
    assert apply_pronunciations("Abri uma issue, pedi review da feature e fiz o rebase antes do release.", table) == \
        "Abri uma íchu, pedi riviú da fítchur e fiz o ribêiz antes do rilís."
    assert apply_pronunciations("O README do VS Code cita o TypeScript e o Wi-Fi.", table) == \
        "O rídmi do VS côud cita o táipscript e o uai fai."
    assert apply_pronunciations("Builds, bugs, issues e threads.", table) == "bilds, bâgs, íchus e tréds."


def test_builtin_file_leaves_portuguese_words_and_loans_the_voice_already_says_alone():
    table = builtin_pronunciations()
    text = "A data do time, o cache do site, o log do deploy e o push do commit."
    assert apply_pronunciations(text, table) == text


def test_acronyms_the_voice_reads_as_roman_numerals_are_spelled_out_only_in_capitals():
    table = builtin_pronunciations()
    assert apply_pronunciations("O arquivo MD, o time de ML, a IDE e os IDs.", table) == \
        "O arquivo eme dê, o time de eme éle, a i dê é e os ai dis."
    assert apply_pronunciations("md, ml, ide, ids, Md e Id.", table) == "md, ml, ide, ids, Md e Id."
    assert apply_pronunciations("O século XX, o capítulo IV e Luís XIV.", table) == "O século XX, o capítulo IV e Luís XIV."


def test_builtin_file_has_one_line_for_each_word():
    source = files("sloth").joinpath("data", "pronuncias.txt").read_text(encoding="utf-8")
    written = [line.split("=", 1)[0].strip() for line in source.splitlines()
               if "=" in line and not line.lstrip().startswith("#")]
    keys = [word_key(word) for word in written]
    assert sorted(key for key in set(keys) if keys.count(key) > 1) == []
    assert len(builtin_pronunciations()) == len(written)


def test_a_written_form_with_a_hyphen_wins_over_the_word_it_starts_with():
    table = {"pop": "estouro", "pop-up": "pópâp", "UP": "para cima"}
    assert apply_pronunciations("O pop-up e o pop. Pop-ups, pops e pop-upx.", table) == \
        "O pópâp e o estouro. pópâps, estouros e estouro-upx."
    assert apply_pronunciations("UP, UPs, UPS e up.", table) == "para cima, para cimas, UPS e up."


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
    assert apply_pronunciations("GitHub Github github GITHUB gitHUB GitHubber", table) == \
        "guit râb guit râb guit râb guit râb guit râb GitHubber"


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


# -- the plural ----------------------------------------------------------------------------------------------------------


def test_a_word_is_also_found_with_an_s_and_said_with_one():
    table = {"application": "apliqueichon"}
    assert apply_pronunciations("application, Applications e APPLICATIONS", table) == (
        "apliqueichon, apliqueichons e apliqueichons")


def test_a_line_for_the_plural_itself_wins_over_the_rule():
    table = {"application": "apliqueichon", "applications": "apliqueichões"}
    assert apply_pronunciations("application e applications", table) == "apliqueichon e apliqueichões"
    assert apply_pronunciations("applications", {"applications": "x", "application": "y"}) == "x"


def test_the_plural_of_a_word_in_capitals_keeps_the_capitals_rule():
    table = {"API": "á pê i"}
    assert apply_pronunciations("API, APIs, apis, APIS e Apis", table) == "á pê i, á pê is, apis, APIS e Apis"


def test_the_plural_of_an_entry_of_two_words():
    table = {"hard drive": "rard draive"}
    assert apply_pronunciations("um hard drive e dois hard drives", table) == "um rard draive e dois rard draives"


def test_a_spoken_form_that_does_not_end_in_a_letter_has_no_plural():
    table = {"etc": "etcetera,", "ok": "ok!"}
    assert apply_pronunciations("etcs e oks e etc", table) == "etcs e oks e etcetera,"


def test_only_an_s_is_added_and_a_word_that_ends_in_s_has_none():
    table = {"process": "prosses", "bus": "bâs"}
    assert apply_pronunciations("processes, process e buss", table) == "processes, prosses e buss"


def test_a_plural_is_a_whole_word_too():
    assert apply_pronunciations("applicationsx e xapplications", {"application": "a"}) == "applicationsx e xapplications"


def test_the_plural_of_a_word_with_another_capitalisation_in_the_table():
    table = {"GitHub": "guit râb"}
    assert apply_pronunciations("GitHubs, githubs e GITHUBS", table) == "guit râbs, guit râbs e guit râbs"


def test_the_owners_table_reads_the_plural_of_application():
    table = {"hold": "rold", "application": "apliqueichon"}
    assert apply_pronunciations("applications on hold", table) == "apliqueichons on rold"

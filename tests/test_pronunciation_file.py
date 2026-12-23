"""The owner's pronunciation file as the window edits it: one word's line set or removed, every other line kept as the
person left it, a file it cannot read never written over, and nothing half written."""

import os

import pytest

from sloth import texts
from sloth.pronunciation_file import NotAllowed, Problem, Unreadable, problem, read_table, remove_word, set_word


@pytest.fixture(autouse=True)
def portuguese(monkeypatch):
    monkeypatch.setenv("SLOTH_LANG", "pt")


def test_a_missing_file_is_created_with_its_explanation_and_the_word(tmp_path):
    path = tmp_path / "sub" / "pronuncias.txt"
    set_word(path, "GitHub", "guit râb")
    assert path.read_bytes() == (texts.PRONUNCIATIONS_HEADER + "GitHub = guit râb\n").encode("utf-8")


def test_every_other_line_is_kept_byte_for_byte_and_a_new_word_goes_last(tmp_path):
    path = tmp_path / "p.txt"
    original = "# minhas\r\n\r\nRAM = rame\r\nisto não é uma linha\r\n   # GitHub = velho\r\nzz =\r\nGPU = gê pê u".encode()
    path.write_bytes(original)
    set_word(path, "GitHub", "guit râb")
    assert path.read_bytes() == original + "\r\nGitHub = guit râb\r\n".encode()


def test_the_same_word_in_another_capitalisation_is_replaced_where_it_was_and_its_repeats_removed(tmp_path):
    path = tmp_path / "p.txt"
    path.write_text("# c\ngithub = a\nRAM = r\n  Github=b  \nGITHUB = g\nram = x\n", encoding="utf-8")
    set_word(path, "  GitHub ", " guit râb ")
    assert path.read_text(encoding="utf-8") == "# c\nGitHub = guit râb\nRAM = r\nGITHUB = g\nram = x\n"


def test_a_word_in_capitals_is_not_the_same_word_as_its_letters_in_another_capitalisation(tmp_path):
    path = tmp_path / "p.txt"
    path.write_text("ram = rã\n", encoding="utf-8")
    set_word(path, "RAM", "ram")
    assert path.read_text(encoding="utf-8") == "ram = rã\nRAM = ram\n"
    assert read_table(path) == {"ram": "rã", "RAM": "ram"}


def test_removing_takes_every_line_of_the_word_and_nothing_else(tmp_path):
    path = tmp_path / "p.txt"
    path.write_bytes(b"# c\r\nGitHub = a\r\nRAM = r\r\ngithub = b\r\n# github = c\r\n")
    assert remove_word(path, "GITHUB ") is False  # all in capitals: a word of its own, which the file does not have
    assert remove_word(path, " github") is True
    assert path.read_bytes() == b"# c\r\nRAM = r\r\n# github = c\r\n"


def test_removing_a_word_the_file_does_not_have_changes_nothing(tmp_path):
    path = tmp_path / "p.txt"
    path.write_bytes(b"\xef\xbb\xbfRAM = r")
    before = path.stat().st_mtime_ns
    assert remove_word(path, "GPU") is False
    assert path.read_bytes() == b"\xef\xbb\xbfRAM = r" and path.stat().st_mtime_ns == before
    missing = tmp_path / "nada.txt"
    assert remove_word(missing, "GPU") is False and not missing.exists()


def test_a_byte_order_mark_is_read_and_the_file_is_written_back_as_plain_utf8(tmp_path):
    path = tmp_path / "p.txt"
    path.write_bytes(b"\xef\xbb\xbfRAM = rame\n")
    assert read_table(path) == {"RAM": "rame"}
    set_word(path, "GPU", "gê pê u")
    assert path.read_bytes() == "RAM = rame\nGPU = gê pê u\n".encode()


def test_a_file_that_cannot_be_read_is_never_written_over(tmp_path):
    path = tmp_path / "p.txt"
    path.write_bytes(b"\xff = x\n")
    with pytest.raises(Unreadable):
        read_table(path)
    with pytest.raises(Unreadable):
        set_word(path, "GitHub", "guit râb")
    with pytest.raises(Unreadable):
        remove_word(path, "x")
    assert path.read_bytes() == b"\xff = x\n"


def test_a_folder_where_the_file_should_be_is_unreadable(tmp_path):
    path = tmp_path / "p.txt"
    path.mkdir()
    with pytest.raises(Unreadable):
        set_word(path, "GitHub", "guit râb")


def test_a_write_that_fails_leaves_the_old_file_whole_and_no_temporary_file(tmp_path, monkeypatch):
    path = tmp_path / "p.txt"
    path.write_text("RAM = rame\n", encoding="utf-8")

    def broken(source, target):
        raise PermissionError("in use")

    monkeypatch.setattr(os, "replace", broken)
    with pytest.raises(OSError):
        set_word(path, "GitHub", "guit râb")
    assert path.read_text(encoding="utf-8") == "RAM = rame\n"
    assert [p.name for p in tmp_path.iterdir()] == ["p.txt"]


def test_reading_a_missing_file_is_an_empty_table(tmp_path):
    assert read_table(tmp_path / "nada.txt") == {}


@pytest.mark.parametrize("word, spelling, expected", [
    ("", "x", Problem.WORD_EMPTY),
    ("   ", "x", Problem.WORD_EMPTY),
    ("a=b", "x", Problem.WORD_EQUALS),
    ("#tag", "x", Problem.WORD_HASH),
    (" # tag", "x", Problem.WORD_HASH),
    ("a\nb", "x", Problem.WORD_LINE_BREAK),
    ("a\rb", "x", Problem.WORD_LINE_BREAK),
    ("a\u2028b", "x", Problem.WORD_LINE_BREAK),
    ("GitHub", "", Problem.SPELLING_EMPTY),
    ("GitHub", "  ", Problem.SPELLING_EMPTY),
    ("GitHub", "guit\nrâb", Problem.SPELLING_LINE_BREAK),
    ("Git#Hub", "a = b # c", None),
    ("RAM DDR5", "ram dê dê erre cinco", None),
])
def test_what_a_word_and_a_spelling_may_not_be(tmp_path, word, spelling, expected):
    assert problem(word, spelling) is expected
    path = tmp_path / "p.txt"
    if expected is None:
        set_word(path, word, spelling)
        assert read_table(path) == {word.strip(): spelling.strip()}
    else:
        with pytest.raises(NotAllowed) as raised:
            set_word(path, word, spelling)
        assert raised.value.problem is expected and not path.exists()


def test_the_word_alone_can_be_checked():
    assert problem("GitHub") is None and problem("a=b") is Problem.WORD_EQUALS and problem("") is Problem.WORD_EMPTY

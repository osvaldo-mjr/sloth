"""What the pronunciations window shows and does, without a window: its rows, what choosing one puts in the fields,
when Remove applies, what Save and Remove do to the file and to the rows, and what each hear button hands the voice."""

import pytest

from sloth import texts
from sloth.app import PronunciationTable
from sloth.pronunciation_screen import Row, Screen, rows_of
from sloth.speech import prepare
from sloth.speech.segments import Pause, Segment

SHIPPED = {"RAM": "ram", "GitHub": "guit râb", "Ctrl": "contrôu", "Nvidia": "envídia", "byte": "baite"}


@pytest.fixture(autouse=True)
def portuguese(monkeypatch):
    monkeypatch.setenv("SLOTH_LANG", "pt")


class Rig:
    def __init__(self, path, shipped=SHIPPED):
        self.path = path
        self.spoken = []
        self.table = PronunciationTable(path, builtin=shipped)
        self.screen = Screen(path, shipped, self.table, self.spoken.append)


@pytest.fixture
def rig(tmp_path):
    return Rig(tmp_path / "pronuncias.txt")


def words(view):
    return [(row.written, row.spoken, row.yours) for row in view.rows]


def test_the_owners_words_come_first_then_the_shipped_each_alphabetical_without_capitals_or_accents():
    owner = {"zebra": "zé", "Ábaco": "a", "beta": "b", "alfa": "a2"}
    shipped = {"Ctrl": "c", "byte": "b", "RAM": "r", "Égua": "e", "dado": "d"}
    assert [(row.written, row.yours) for row in rows_of(owner, shipped)] == [
        ("Ábaco", True), ("alfa", True), ("beta", True), ("zebra", True),
        ("byte", False), ("Ctrl", False), ("dado", False), ("Égua", False), ("RAM", False)]


def test_a_shipped_word_the_owner_replaced_appears_once_as_his():
    rows = rows_of({"github": "guit rabe"}, {"GitHub": "guit râb", "RAM": "ram"})
    assert rows == [Row("github", "guit rabe", True), Row("RAM", "ram", False)]
    assert [row.source for row in rows] == ["tua", "vem com o Sloth"]


def test_a_shipped_word_in_capitals_is_not_replaced_by_its_letters_in_lowercase():
    rows = rows_of({"ram": "rã"}, {"RAM": "ram"})
    assert rows == [Row("ram", "rã", True), Row("RAM", "ram", False)]


def test_opening_reads_the_file_and_says_when_it_applies(rig):
    rig.path.write_text("# minhas\ngithub = guit rabe\n", encoding="utf-8")
    view = rig.screen.open()
    assert words(view)[0] == ("github", "guit rabe", True)
    assert ("GitHub", "guit râb", False) not in words(view)
    assert view.status == "Vale a partir da próxima leitura." and view.selected is None
    assert (view.word, view.spelling, view.removable) == ("", "", False)


def test_opening_again_reads_the_file_afresh(rig):
    rig.screen.open()
    rig.path.write_text("zz = zê zê\n", encoding="utf-8")
    assert words(rig.screen.open())[0] == ("zz", "zê zê", True)


def test_choosing_a_row_puts_its_word_and_spelling_in_the_fields(rig):
    rig.path.write_text("zz = zê zê\n", encoding="utf-8")
    view = rig.screen.open()
    index = words(view).index(("Ctrl", "contrôu", False))
    view = rig.screen.choose(index)
    assert (view.word, view.spelling, view.selected, view.removable) == ("Ctrl", "contrôu", index, False)
    view = rig.screen.choose(0)
    assert (view.word, view.spelling, view.selected, view.removable) == ("zz", "zê zê", 0, True)


def test_remove_applies_only_to_a_word_of_the_owners_in_the_left_field(rig):
    rig.path.write_text("github = guit rabe\nram = rã\n", encoding="utf-8")
    rig.screen.open()
    assert rig.screen.typed("GITHUB", "").removable is False  # all in capitals: another word
    assert rig.screen.typed("  GitHub ", "").removable is True
    assert rig.screen.typed("RAM", "").removable is False
    assert rig.screen.typed("Ram", "").removable is True
    assert rig.screen.typed("byte", "x").removable is False
    assert rig.screen.typed("", "x").removable is False
    view = rig.screen.typed("Ram", "rã")
    assert (view.word, view.spelling) == ("Ram", "rã")


def test_a_save_that_worked_writes_the_file_empties_the_fields_and_says_what_was_saved(rig):
    rig.screen.open()
    view = rig.screen.save(" zz ", " zê zê ")
    assert "zz = zê zê\n" in rig.path.read_text(encoding="utf-8")
    assert Row("zz", "zê zê", True) in view.rows  # the list read again, with the saved word in it
    assert (view.word, view.spelling, view.selected, view.removable) == ("", "", None, False)
    assert view.status == "Guardado: zz"


def test_after_a_save_the_next_word_starts_from_empty_fields_and_the_saved_line_stays_said(rig):
    rig.screen.open_on("Kubernetes")  # opened by the pronunciation shortcut on a word
    view = rig.screen.save("Kubernetes", "kubernêtis")
    assert (view.word, view.spelling, view.selected, view.status) == ("", "", None, "Guardado: Kubernetes")
    view = rig.screen.typed("R", "")
    assert view.status == "Guardado: Kubernetes"  # typing alone does not hide it


def test_a_save_says_what_was_saved_in_english_when_the_language_is_english(rig, monkeypatch):
    monkeypatch.setenv("SLOTH_LANG", "en")
    rig.screen.open()
    assert rig.screen.save("application", "apliqueichon").status == "Saved: application"


def test_saving_a_shipped_word_makes_it_the_owners(rig):
    rig.screen.open()
    view = rig.screen.save("github", "guit rabe")
    assert Row("github", "guit rabe", True) in view.rows
    assert [row.written for row in view.rows].count("GitHub") == 0
    assert prepare(None, "o GitHub", rig.table()) == [Segment("o guit rabe", Pause.END)]


def test_removing_a_word_that_also_ships_brings_the_shipped_spelling_back(rig):
    rig.screen.open()
    rig.screen.save("github", "guit rabe")
    view = rig.screen.remove("github", "guit rabe")
    assert "github" not in rig.path.read_text(encoding="utf-8")
    assert view.rows[view.selected] == Row("GitHub", "guit râb", False)
    assert (view.word, view.spelling, view.removable) == ("GitHub", "guit râb", False)


def test_removing_a_word_of_the_owners_alone_keeps_what_was_typed_so_saving_again_undoes_it(rig):
    rig.screen.open()
    rig.screen.save("zz", "zê zê")
    view = rig.screen.remove("zz", "zê zê")
    assert ("zz", "zê zê", True) not in words(view)
    assert (view.word, view.spelling, view.selected, view.removable) == ("zz", "zê zê", None, False)


def test_a_shipped_word_alone_cannot_be_removed(rig):
    rig.screen.open()
    before = rig.path.exists()
    view = rig.screen.remove("Ctrl", "contrôu")
    assert rig.path.exists() == before and ("Ctrl", "contrôu", False) in words(view)


@pytest.mark.parametrize("word, spelling, message", [
    ("", "x", "PRON_WORD_EMPTY"),
    ("zz", " ", "PRON_SPELLING_EMPTY"),
    ("a=b", "x", "PRON_WORD_EQUALS"),
    ("#a", "x", "PRON_WORD_HASH"),
    ("a\nb", "x", "PRON_LINE_BREAK"),
    ("a", "x\ny", "PRON_LINE_BREAK"),
])
def test_what_cannot_be_saved_is_said_on_the_last_line_and_the_file_is_not_touched(rig, word, spelling, message):
    rig.screen.open()
    view = rig.screen.save(word, spelling)
    assert view.status == getattr(texts, message) and not rig.path.exists()
    assert (view.word, view.spelling) == (word, spelling)


def test_a_file_that_cannot_be_read_shows_the_shipped_words_and_is_not_written_over(rig):
    rig.path.write_bytes(b"\xff = x\n")
    view = rig.screen.open()
    assert view.status == texts.PRON_UNREADABLE and all(not row.yours for row in view.rows)
    view = rig.screen.save("zz", "zê")
    assert view.status == texts.PRON_UNREADABLE and rig.path.read_bytes() == b"\xff = x\n"


def test_a_file_that_cannot_be_written_is_said(rig, monkeypatch):
    import sloth.pronunciation_screen as screen_module

    def refused(path, word, spelling):
        raise PermissionError("in use")

    rig.screen.open()
    monkeypatch.setattr(screen_module, "set_word", refused)
    view = rig.screen.save("zz", "zê")
    assert view.status == texts.PRON_UNWRITABLE and (view.word, view.spelling) == ("zz", "zê")


def test_a_message_gives_way_to_the_usual_line_on_the_next_thing_that_works(rig):
    rig.screen.open()
    assert rig.screen.save("", "x").status == texts.PRON_WORD_EMPTY
    assert rig.screen.typed("zz", "x").status == texts.PRON_WORD_EMPTY  # typing alone does not hide it
    assert rig.screen.save("zz", "x").status == texts.PRON_SAVED.format(word="zz")


def test_hearing_it_as_it_is_today_is_a_real_reading_of_the_word_with_the_saved_table(rig):
    rig.screen.open()
    rig.screen.save("zz", "zê zê")
    view = rig.screen.hear_today("zz", "")
    assert rig.spoken == [prepare(None, "zz", rig.table())] == [[Segment("zê zê", Pause.END)]]
    assert view.status == texts.PRON_APPLIES
    rig.screen.hear_today("GITHUB", "")
    assert rig.spoken[-1] == [Segment("guit râb", Pause.END)]


def test_hearing_it_as_it_is_today_is_portuguese_even_when_the_words_are_english(rig):
    # The table it is there to try is Portuguese spellings, which only the Portuguese voice reads.
    rig.screen.open()
    rig.screen.hear_today("the byte of the file is on the disk", "")
    assert rig.spoken == [[Segment("the baite of the file is on the disk", Pause.END)]]


def test_hearing_it_this_way_says_the_right_field_as_typed(rig):
    rig.screen.open()
    rig.screen.hear_this_way("", "guit rabe, ")
    assert rig.spoken == [[Segment("guit rabe, ", Pause.END)]]


def test_an_empty_field_hears_nothing_and_says_so(rig):
    rig.screen.open()
    assert rig.screen.hear_today("  ", "x").status == texts.PRON_WORD_EMPTY
    assert rig.screen.hear_this_way("zz", "  ").status == texts.PRON_SPELLING_EMPTY
    assert rig.screen.hear_today("✅", "x").status == texts.PRON_NOTHING_TO_SAY
    assert rig.spoken == []


def test_a_voice_that_refuses_is_said_and_never_raised(rig):
    def broken(segments):
        raise RuntimeError("no reader")

    screen = Screen(rig.path, SHIPPED, rig.table, broken)
    screen.open()
    assert screen.hear_this_way("", "x").status == texts.READING_FAILED


def test_the_window_speaks_english_when_the_language_is_english(rig, monkeypatch):
    monkeypatch.setenv("SLOTH_LANG", "en")
    view = rig.screen.open()
    assert view.status == "Applies from the next reading." and view.rows[0].source == "comes with Sloth"


def test_the_row_of_the_word_in_the_left_field_is_the_one_selected(rig):
    rig.path.write_text("zz = zê zê\n", encoding="utf-8")
    view = rig.screen.open()
    assert view.selected is None
    view = rig.screen.typed("ctrl", "")
    assert view.rows[view.selected] == Row("Ctrl", "contrôu", False)
    assert rig.screen.typed("Ctr", "").selected is None
    assert rig.screen.typed(" Zz ", "").selected == 0
    assert rig.screen.typed("CTRL", "").selected is None  # all in capitals: a word of its own, not listed


def test_opened_on_a_shipped_word_it_shows_the_word_its_spelling_and_selects_its_row(rig):
    view = rig.screen.open_on("github")
    assert (view.word, view.spelling, view.removable) == ("github", "guit râb", False)
    assert view.rows[view.selected] == Row("GitHub", "guit râb", False)
    assert view.status == texts.PRON_APPLIES


def test_opened_on_a_word_of_the_owners_it_shows_his_spelling_read_afresh(rig):
    rig.screen.open()
    rig.path.write_text("GitHub = guit rabe\nzz = zê zê\n", encoding="utf-8")
    view = rig.screen.open_on("github")  # not all capitals in the file, so the same word in any capitalisation
    assert (view.word, view.spelling, view.removable) == ("github", "guit rabe", True)
    assert view.rows[view.selected] == Row("GitHub", "guit rabe", True)


def test_opened_on_a_word_all_in_capitals_it_opens_on_the_line_a_reading_says_it_with(rig):
    # A reading says GITHUB with the GitHub line, so that is the line to fix: the left field holds it as it is written.
    view = rig.screen.open_on("GITHUB")
    assert (view.word, view.spelling) == ("GitHub", "guit râb")
    assert view.rows[view.selected] == Row("GitHub", "guit râb", False)
    assert rig.screen.typed("GITHUB", "").selected is None  # typed in the left field it is still a word of its own


def test_opened_on_lowercase_letters_it_does_not_open_on_a_line_all_in_capitals(rig):
    view = rig.screen.open_on("ram")  # RAM matches only in capitals, so a reading leaves "ram" alone
    assert (view.word, view.spelling, view.selected) == ("ram", "", None)


def test_opened_on_a_word_the_table_does_not_have_the_right_field_is_empty(rig):
    view = rig.screen.open_on("Kubernetes")
    assert (view.word, view.spelling, view.selected, view.removable) == ("Kubernetes", "", None, False)
    assert rig.screen.open_on("CTRL").word == "Ctrl"  # all in capitals: the line a reading says it with


def test_opened_on_nothing_both_fields_are_empty_whatever_they_held(rig):
    rig.screen.open_on("Ctrl")
    view = rig.screen.open_on("")
    assert (view.word, view.spelling, view.selected) == ("", "", None)


def test_opened_on_a_word_when_the_file_cannot_be_read_it_says_so_and_uses_the_shipped_spelling(rig):
    rig.path.write_bytes(b"\xff = x\n")
    view = rig.screen.open_on("Ctrl")
    assert (view.spelling, view.status) == ("contrôu", texts.PRON_UNREADABLE)

"""The last-reading file: it parses back as a case file with the segments that were read."""

import pytest
from casefile import load_case, parse_spoken_line

from sloth.capture import Captured
from sloth.last_reading import drop_if_not_kept, write_last_reading
from sloth.speech.segments import Pause, Segment

SEGMENTS = [Segment("Olá, mundo.", Pause.SENTENCE), Segment("Segunda >> linha", Pause.PARAGRAPH), Segment("Fim", Pause.END)]


def test_segment_lines_parse_back(tmp_path):
    path = tmp_path / "ultima-leitura.txt"
    write_last_reading(path, Captured(html=None, text="Olá, mundo.\nSegunda"), SEGMENTS)
    lines = path.read_text(encoding="utf-8").split("\n")
    spoken = lines[lines.index("== spoken") + 1 :]
    assert [parse_spoken_line(line) for line in spoken if line.strip()] == SEGMENTS


def test_written_file_is_a_loadable_case_with_the_text(tmp_path):
    path = tmp_path / "x.txt"
    write_last_reading(path, Captured(html=None, text="Olá\nmundo"), SEGMENTS)
    case = load_case(path)
    assert case.text == "Olá\nmundo" and case.html is None and case.spoken == SEGMENTS


@pytest.mark.parametrize("language, words", [("pt", "última leitura"), ("en", "last reading")])
def test_the_header_is_in_the_chosen_language_and_still_a_comment(tmp_path, monkeypatch, language, words):
    monkeypatch.setenv("SLOTH_LANG", language)
    path = tmp_path / "x.txt"
    write_last_reading(path, Captured(html=None, text="um"), SEGMENTS[:1])
    first = path.read_text(encoding="utf-8").split("\n")[0]
    assert first.startswith("# Sloth: ") and words in first
    assert load_case(path).text == "um"


def test_an_english_segment_is_written_with_its_language_and_parses_back(tmp_path):
    path = tmp_path / "x.txt"
    segments = [Segment("Olá.", Pause.PARAGRAPH), Segment("Open the file.", Pause.SENTENCE, "en"),
                Segment("Then save it >> now.", Pause.END, "en")]
    write_last_reading(path, Captured(None, "Olá.\n\nOpen the file. Then save it >> now."), segments)
    lines = path.read_text(encoding="utf-8").split("\n")
    assert lines[lines.index("== spoken") + 1:] == ["Olá. >> paragraph", "Open the file. >> sentence en",
                                                   "Then save it >> now. >> end en", ""]
    assert load_case(path).spoken == segments


def test_html_is_decoded_with_errors_replaced(tmp_path):
    path = tmp_path / "x.txt"
    html = "<p>ação</p>".encode("utf-8") + b"\xff"
    write_last_reading(path, Captured(html=html, text="ação"), SEGMENTS[:1])
    case = load_case(path)
    assert case.html == "<p>ação</p>\ufffd" and case.text is None


def test_no_temporary_file_is_left_and_an_old_file_is_replaced(tmp_path):
    path = tmp_path / "x.txt"
    write_last_reading(path, Captured(None, "um"), SEGMENTS[:1])
    write_last_reading(path, Captured(None, "dois"), SEGMENTS[:1])
    assert load_case(path).text == "dois"
    assert [p.name for p in tmp_path.iterdir()] == ["x.txt"]


def test_an_old_last_reading_is_deleted_when_it_is_no_longer_kept(tmp_path):
    path = tmp_path / "ultima-leitura.txt"
    write_last_reading(path, Captured(None, "um"), SEGMENTS[:1])
    drop_if_not_kept(path, keep=True)
    assert path.exists()
    drop_if_not_kept(path, keep=False)
    assert not path.exists()
    drop_if_not_kept(path, keep=False)  # nothing there: nothing to do

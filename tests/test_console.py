"""What a program run by the installer prints reaches the installer's window through a pipe: it is written in the code
page the console reads it in, or its accents come out as other letters."""

import io

import pytest

from sloth import texts
from sloth.win import console

# What `python -m sloth.models` and `python -m sloth.voice.chatterbox_check` print in the installers' windows.
PRINTED = ("MODELS_IN_PLACE", "MODELS_DOWNLOADING", "MODELS_CHECKED", "MODELS_UNKNOWN", "MODELS_MISMATCH",
           "CHATTERBOX_PIECE_MISSING")


class Stream:
    def __init__(self, terminal=False, refuses=None):
        self.terminal, self.refuses, self.changes = terminal, refuses, []

    def isatty(self):
        return self.terminal

    def reconfigure(self, **change):
        if self.refuses:
            raise self.refuses
        self.changes.append(change)


def piped(page):
    """A real text stream over bytes, as stdout is when the installer reads it, after the console's page is taken."""
    raw = io.BytesIO()
    stream = io.TextIOWrapper(raw, encoding="cp1252", write_through=True)
    console.write_as_the_console_reads((stream,), page=lambda: page)
    return stream, raw


def test_a_piped_stream_takes_the_console_page_and_never_fails_on_a_letter_it_lacks():
    stream = Stream()
    console.write_as_the_console_reads((stream,), page=lambda: 850)
    assert stream.changes == [{"encoding": "cp850", "errors": "replace"}]


def test_a_stream_that_is_the_console_itself_is_left_alone():
    stream = Stream(terminal=True)
    console.write_as_the_console_reads((stream,), page=lambda: 850)
    assert stream.changes == []


def test_without_a_console_nothing_changes():
    stream = Stream()
    console.write_as_the_console_reads((stream,), page=lambda: 0)
    assert stream.changes == []


def test_a_missing_stream_is_skipped():  # pythonw has no stdout at all
    stream = Stream()
    console.write_as_the_console_reads((None, stream), page=lambda: 850)
    assert stream.changes == [{"encoding": "cp850", "errors": "replace"}]


@pytest.mark.parametrize("refusal", [LookupError("unknown encoding: cp99999"), ValueError("closed"),
                                     io.UnsupportedOperation("not a text stream")])
def test_a_stream_that_cannot_change_is_left_as_it_is(refusal):
    console.write_as_the_console_reads((Stream(refuses=refusal),), page=lambda: 99999)


def test_what_is_written_is_read_back_right_in_the_console_page():
    stream, raw = piped(850)
    stream.write("Os arquivos do modelo já estão no lugar.")
    assert raw.getvalue().decode("cp850") == "Os arquivos do modelo já estão no lugar."


def test_a_letter_the_page_lacks_becomes_a_question_mark_and_not_an_error():
    stream, raw = piped(850)
    stream.write("pronto…")
    assert raw.getvalue().decode("cp850") == "pronto?"


def test_a_console_in_utf8_is_written_in_utf8():
    stream, raw = piped(65001)
    stream.write("já estão…")
    assert raw.getvalue().decode("utf-8") == "já estão…"


@pytest.mark.parametrize("name", PRINTED)
def test_the_lines_printed_in_the_installer_window_exist_in_the_console_pages(name):
    """850 is the page of a console on a Portuguese Windows; 437 on an English one, where the English is shown."""
    both = texts.SENTENCES[name]
    both.pt.encode("cp850")
    both.en.encode("cp437")

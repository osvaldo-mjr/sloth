"""The program's log: a small rotating UTF-8 file, the console only when there is one, and errors traced without their
message, so the text that was read never reaches the file."""

import io
import logging
import logging.handlers

import pytest

from sloth import logfile, paths


@pytest.fixture
def logger():
    made = logging.getLogger("sloth-test-log")
    made.propagate = False
    yield made
    for handler in list(made.handlers):
        made.removeHandler(handler)
        handler.close()


def test_the_log_file_sits_in_the_local_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert paths.log_file() == tmp_path / "Sloth" / "sloth.log"
    assert paths.log_file().parent.is_dir() and not paths.log_file().exists()


def test_lines_go_to_a_rotating_utf8_file_and_to_the_console(tmp_path, logger):
    console = io.StringIO()
    logfile.set_up(tmp_path / "sloth.log", console, logger)
    logger.info("pronúncia trocada")
    (file_handler,) = [h for h in logger.handlers if isinstance(h, logging.handlers.RotatingFileHandler)]
    assert file_handler.maxBytes == 512 * 1024 and file_handler.backupCount == 2 and file_handler.encoding == "utf-8"
    file_handler.flush()
    assert "pronúncia trocada" in (tmp_path / "sloth.log").read_text(encoding="utf-8")
    assert "pronúncia trocada" in console.getvalue()


def test_with_no_console_only_the_file_is_written(tmp_path, logger):
    logfile.set_up(tmp_path / "sloth.log", None, logger)
    ours = [type(h) for h in logger.handlers if type(h).__module__.startswith("logging")]  # pytest adds its own
    assert ours == [logging.handlers.RotatingFileHandler]


def test_debug_lines_never_reach_the_file(tmp_path, logger):
    # kokoro-onnx logs the phonemes of what it reads at DEBUG.
    logfile.set_up(tmp_path / "sloth.log", None, logger)
    logger.setLevel(logging.DEBUG)
    logger.debug("Phonemes: segredo")
    for handler in logger.handlers:
        handler.flush()
    assert "segredo" not in (tmp_path / "sloth.log").read_text(encoding="utf-8")


def test_the_file_keeps_two_older_copies_at_most(tmp_path, logger):
    logfile.set_up(tmp_path / "sloth.log", None, logger)
    line = "x" * 1000
    for _ in range(2000):  # about 2 MB, four times what one file holds
        logger.info(line)
    names = sorted(p.name for p in tmp_path.iterdir())
    assert names == ["sloth.log", "sloth.log.1", "sloth.log.2"]
    assert all(p.stat().st_size <= 512 * 1024 + 2000 for p in tmp_path.iterdir())


def test_a_file_that_cannot_be_opened_leaves_the_console(tmp_path, logger):
    console = io.StringIO()
    folder = tmp_path / "sloth.log"
    folder.mkdir()  # a folder where the file should be
    logfile.set_up(folder, console, logger)
    logger.info("ainda aqui")
    assert "ainda aqui" in console.getvalue() and "could not be opened" in console.getvalue()


def test_a_trace_names_the_error_and_where_it_was_raised_but_not_its_message():
    def deep(text):
        raise ValueError(f"Nothing to synthesize, {text!r} produced no phonemes")  # as kokoro-onnx words it

    secret = "seg" + "redo"  # so the source lines a trace quotes do not hold it either
    try:
        deep(secret)
    except ValueError as error:
        trace = logfile.trace(error)
    assert "ValueError" in trace and "deep" in trace and "test_logfile.py" in trace
    assert "segredo" not in trace

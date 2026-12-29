"""The check of the second voice the installer runs, with a small script standing in for the voice's own check."""

import json
import sys
from pathlib import Path

import pytest

from sloth import paths, texts
from sloth.config import CHATTERBOX
from sloth.voice import chatterbox_check, choice

CHILD = """import json, sys
print(json.dumps(sys.argv[1:]))
print("where it came from", file=sys.stderr)
sys.exit({code})
"""


@pytest.fixture(autouse=True)
def voice(tmp_path, monkeypatch):
    """Everything the check needs and no `ready`, which the voice's own check has yet to write."""
    program = tmp_path / "program"
    monkeypatch.delenv("SLOTH_PROFILE", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setattr(paths, "chatterbox_program_dir", lambda: program)
    monkeypatch.setattr(choice, "_python", lambda: Path(sys.executable))
    program.mkdir()
    (program / "check.py").write_text(CHILD.format(code=0), encoding="utf-8")
    paths.chatterbox_weights_dir().mkdir(parents=True)
    (paths.chatterbox_weights_dir() / "reference.flac").write_bytes(b"")
    return program


@pytest.mark.parametrize("child, code", [(0, 0), (1, 1), (3, 3), (2, 1), (-1073741819, 1)])
def test_the_childs_exit_code_is_passed_on_and_any_but_the_known_ones_is_1(voice, child, code):
    (voice / "check.py").write_text(CHILD.format(code=child), encoding="utf-8")
    assert chatterbox_check.run() == code
    assert not (paths.chatterbox_weights_dir() / "ready").exists()  # the voice's own check writes it, not this


def test_the_child_is_given_the_workers_folders_and_clip_and_what_it_prints_comes_through(voice, capfd):
    chatterbox_check.run()
    out, err = capfd.readouterr()
    weights = paths.chatterbox_weights_dir()
    assert json.loads(out) == ["--weights", str(weights), "--reference", str(weights / "reference.flac")]
    assert err.strip() == "where it came from"
    command, worker = choice.program_command("check.py"), choice.make_engine(CHATTERBOX).command
    assert command[1] == str(voice / "check.py") and worker[1] == str(voice / "worker.py")
    assert command[0] == worker[0] and command[2:] == worker[2:]


@pytest.mark.parametrize("piece", ["python.exe", "check.py", "reference.flac"])
def test_a_missing_piece_is_one_line_with_its_name_and_nothing_is_started(voice, monkeypatch, capfd, piece):
    if piece == "python.exe":
        monkeypatch.setattr(choice, "_python", lambda: voice / ".venv" / "Scripts" / piece)
    else:
        folder = voice if piece == "check.py" else paths.chatterbox_weights_dir()
        (folder / piece).unlink()
    monkeypatch.setattr(chatterbox_check.subprocess, "run", lambda *a, **k: pytest.fail("nothing must be started"))
    assert chatterbox_check.run() == 1
    assert capfd.readouterr().out.splitlines() == [texts.CHATTERBOX_PIECE_MISSING.format(name=piece)]


def test_a_python_that_does_not_start_is_one_line_and_exit_code_1(voice, monkeypatch, capfd):
    broken = voice / "python.exe"
    broken.write_bytes(b"not a program")
    monkeypatch.setattr(choice, "_python", lambda: broken)
    assert chatterbox_check.run() == 1
    assert len(capfd.readouterr().out.splitlines()) == 1

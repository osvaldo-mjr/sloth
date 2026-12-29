# SPDX-License-Identifier: GPL-3.0-only
"""The installer's check against fake voices: its exit codes, the file `ready`, and the one line of a failure."""

import io

import numpy as np
import pytest

from capricore.inference import SpeechGenerationLimit
from check import check
from errors import NoCard

SOUND = np.full(2400, 0.1, dtype=np.float32)


class OutOfMemoryError(RuntimeError):
    """PyTorch's, which is recognised by its name."""


def voice(*results):
    """A `load` whose voice gives these one by one, raising the errors among them."""
    results = list(results)

    def speak(text, language, speed):
        result = results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result

    return lambda: speak


def failing(error):
    def load():
        raise error

    return load


def outcome(load, weights):
    out = io.BytesIO()
    return check(load, weights, out), out.getvalue().decode()


def test_a_voice_that_speaks_leaves_the_file_ready(tmp_path):
    assert outcome(voice(SOUND), tmp_path) == (0, "")
    assert (tmp_path / "ready").is_file()


def test_speech_that_ran_on_once_is_no_failure(tmp_path):
    assert outcome(voice(SpeechGenerationLimit(), SOUND), tmp_path) == (0, "")


@pytest.mark.parametrize("error", [
    NoCard(),
    OutOfMemoryError("Tried to allocate 20 MiB"),
    RuntimeError("CUDA error: an illegal memory access was encountered"),
    RuntimeError("cuDNN error: CUDNN_STATUS_NOT_INITIALIZED"),
    RuntimeError("CUDA Graphs are not supported on the selected compute device"),
])
def test_a_card_that_cannot_be_used_is_3(error, tmp_path):
    line = type(error).__name__ + "\n"
    assert outcome(failing(error), tmp_path) == (3, line)
    assert outcome(voice(error), tmp_path) == (3, line)
    assert not (tmp_path / "ready").exists()


def test_a_card_failure_behind_another_error_is_still_the_cards(tmp_path):
    error = ValueError("the loop could not be built")
    error.__cause__ = OutOfMemoryError()
    assert outcome(failing(error), tmp_path) == (3, "ValueError\n")


@pytest.mark.parametrize("error", [FileNotFoundError("ve.pt"), ImportError("torch"), MemoryError(),
                                   RuntimeError("Missing key(s) in state_dict"),
                                   FileNotFoundError(r"C:\cuda\ve.pt")])
def test_anything_else_is_1_and_only_its_type_is_said(error, tmp_path, capsys):
    assert outcome(failing(error), tmp_path) == (1, type(error).__name__ + "\n")
    if str(error):
        assert str(error) not in capsys.readouterr().err


@pytest.mark.parametrize("samples", [np.zeros(0, np.float32), np.zeros(10, np.float32),
                                     np.array([0.1, np.nan], np.float32)])
def test_no_sound_is_a_failure(samples, tmp_path):
    assert outcome(voice(samples), tmp_path) == (1, "NoSound\n")
    assert not (tmp_path / "ready").exists()


def test_a_failed_check_takes_away_an_earlier_ready(tmp_path):
    (tmp_path / "ready").touch()
    assert outcome(failing(ImportError()), tmp_path)[0] == 1
    assert not (tmp_path / "ready").exists()


def test_a_weights_folder_that_is_not_there_is_1(tmp_path):
    assert outcome(voice(SOUND), tmp_path / "none") == (1, "FileNotFoundError\n")

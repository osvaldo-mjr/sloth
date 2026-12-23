"""The installer's voice check against fake engines: its exit codes, and the one line it prints when it fails."""

import io

import numpy as np
import pytest

from sloth import check
from sloth.voice.engine import GpuUnavailable, ModelMissing


class FakeEngine:
    def __init__(self, load_error=None, speak_error=None, samples=None):
        self.load_error, self.speak_error = load_error, speak_error
        self.samples = np.zeros(2400, dtype=np.float32) if samples is None else samples
        self.spoken = []

    def load(self):
        if self.load_error:
            raise self.load_error

    def speak(self, text, speed, voice, language):
        if self.speak_error:
            raise self.speak_error
        self.spoken.append((text, voice, language))
        return self.samples


def run(engine=None, make=None):
    out = io.StringIO()
    code = check.run(make or (lambda: engine), out)
    return code, out.getvalue()


def test_a_voice_that_speaks_is_exit_code_0_and_prints_nothing():
    engine = FakeEngine()
    assert run(engine) == (0, "")
    assert engine.spoken == [(check.SENTENCE, "pf_dora", "pt-br")] and check.SENTENCE.strip()  # the Portuguese voice


def test_a_session_that_is_not_on_the_card_is_exit_code_3():
    assert run(FakeEngine(load_error=GpuUnavailable("the model session is not on CUDAExecutionProvider"))) == (
        3, "GpuUnavailable: the model session is not on CUDAExecutionProvider\n")


def test_an_onnxruntime_error_is_the_card_too_and_is_one_line():
    class Fail(Exception):
        __module__ = "onnxruntime.capi.onnxruntime_pybind11_state"

    code, printed = run(FakeEngine(speak_error=Fail("CUDA failure 999\n  unknown error\n")))
    assert code == 3 and printed == "Fail: CUDA failure 999 unknown error\n"


@pytest.mark.parametrize("error", [ModelMissing(r"C:\x\kokoro-v1.0.onnx"), ValueError("bad"), OSError("disk")])
def test_anything_else_is_exit_code_1_with_its_type(error):
    code, printed = run(FakeEngine(load_error=error))
    assert code == 1 and printed == f"{type(error).__name__}: {error}\n"


def test_a_voice_that_returns_no_sound_has_failed():
    code, printed = run(FakeEngine(samples=np.zeros(0, dtype=np.float32)))
    assert code == 1 and printed.count("\n") == 1


def test_an_engine_that_cannot_even_be_made_is_exit_code_1():
    def broken():
        raise ImportError("DLL load failed")

    assert run(make=broken) == (1, "ImportError: DLL load failed\n")

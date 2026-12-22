"""KokoroEngine.load against a fake onnxruntime and a fake kokoro_onnx: telemetry off first, quiet start-up, and the
refusal of a session that did not land on the card. No card, no model is touched."""

import sys
import types

import pytest

from sloth.voice.engine import GpuUnavailable, KokoroEngine, NothingToSay, is_card_failure


class FakeOnnxRuntime(types.ModuleType):
    """Records every call in order; its sessions land on the providers it is told to land on."""

    def __init__(self, lands_on: list[str]) -> None:
        super().__init__("onnxruntime")
        self.calls: list[str] = []
        self.lands_on = lands_on
        self.sessions: list[object] = []
        runtime = self

        class SessionOptions:
            def __init__(self) -> None:
                self.log_severity_level = 2  # onnxruntime's own default prints warnings

        class InferenceSession:
            def __init__(self, path, sess_options=None, providers=None) -> None:
                runtime.calls.append("InferenceSession")
                self.options = sess_options
                self.providers = providers
                runtime.sessions.append(self)

            def get_providers(self) -> list[str]:
                return list(runtime.lands_on)

        self.SessionOptions = SessionOptions
        self.InferenceSession = InferenceSession

    def disable_telemetry_events(self) -> None:
        self.calls.append("disable_telemetry_events")

    def preload_dlls(self) -> None:
        self.calls.append("preload_dlls")

    def set_default_logger_severity(self, level: int) -> None:
        self.calls.append(f"set_default_logger_severity({level})")


class FakeKokoro:
    created: list[object] = []
    texts: list[str] = []
    fail_with: Exception | None = None

    @classmethod
    def from_session(cls, session, voices_path):
        cls.created.append(session)
        return cls()

    def create(self, text, voice, speed, lang):
        FakeKokoro.texts.append(text)
        if FakeKokoro.fail_with is not None:
            raise FakeKokoro.fail_with
        return [0.0] * 10, 24000


@pytest.fixture
def fakes(monkeypatch, tmp_path):
    def install(lands_on):
        runtime = FakeOnnxRuntime(lands_on)
        kokoro = types.ModuleType("kokoro_onnx")
        kokoro.Kokoro = FakeKokoro
        FakeKokoro.created, FakeKokoro.texts, FakeKokoro.fail_with = [], [], None
        monkeypatch.setitem(sys.modules, "onnxruntime", runtime)
        monkeypatch.setitem(sys.modules, "kokoro_onnx", kokoro)
        model, voices = tmp_path / "m.onnx", tmp_path / "v.bin"
        model.write_bytes(b"")
        voices.write_bytes(b"")
        return runtime, KokoroEngine(model, voices)

    return install


def test_telemetry_is_turned_off_before_anything_else_touches_the_library(fakes):
    runtime, engine = fakes(["CUDAExecutionProvider", "CPUExecutionProvider"])
    engine.load()
    assert runtime.calls[0] == "disable_telemetry_events"
    assert runtime.calls.index("disable_telemetry_events") < runtime.calls.index("InferenceSession")


def test_the_session_is_told_to_print_only_errors(fakes):
    runtime, engine = fakes(["CUDAExecutionProvider"])
    engine.load()
    (session,) = runtime.sessions
    assert session.options.log_severity_level == 3  # the Memcpy and ScatterND warnings are not errors
    assert "set_default_logger_severity(3)" in runtime.calls
    assert engine.loaded and FakeKokoro.created == [session]


def test_a_session_that_did_not_land_on_the_card_is_refused(fakes):
    runtime, engine = fakes(["CPUExecutionProvider"])
    with pytest.raises(GpuUnavailable):
        engine.load()
    assert not engine.loaded and FakeKokoro.created == []


def test_a_segment_with_nothing_to_phonemize_raises_nothing_to_say_without_its_text(fakes):
    runtime, engine = fakes(["CUDAExecutionProvider"])
    FakeKokoro.fail_with = ValueError("Nothing to synthesize, 'segredo' produced no phonemes")
    with pytest.raises(NothingToSay) as caught:
        engine.speak("segredo", 1.3)
    assert "segredo" not in str(caught.value) and caught.value.__cause__ is None and caught.value.__suppress_context__


def test_the_library_is_given_the_segment_after_a_comma_so_its_first_sound_is_not_clipped(fakes):
    runtime, engine = fakes(["CUDAExecutionProvider"])
    engine.speak("criar o arquivo", 1.3)
    assert FakeKokoro.texts == [", criar o arquivo"]


@pytest.mark.parametrize("text", ["", "   ", "\n\t "])
def test_a_blank_segment_raises_nothing_to_say_without_calling_the_library(fakes, text):
    runtime, engine = fakes(["CUDAExecutionProvider"])
    with pytest.raises(NothingToSay):
        engine.speak(text, 1.3)
    assert FakeKokoro.texts == []


def test_the_length_reported_for_a_segment_does_not_count_the_lead_in(fakes):
    runtime, engine = fakes(["CUDAExecutionProvider"])
    FakeKokoro.fail_with = ValueError("Nothing to synthesize, 'abc' produced no phonemes")
    with pytest.raises(NothingToSay, match="3 characters"):
        engine.speak("abc", 1.3)


def test_any_other_value_error_is_left_as_it_is(fakes):
    runtime, engine = fakes(["CUDAExecutionProvider"])
    FakeKokoro.fail_with = ValueError("Speed should be between 0.5 and 2.0, got 2.4")
    with pytest.raises(ValueError, match="Speed"):
        engine.speak("x", 2.4)


def test_which_errors_mean_the_card():
    class InvalidArgument(Exception):
        __module__ = "onnxruntime.capi.onnxruntime_pybind11_state"

    assert is_card_failure(GpuUnavailable("x"))
    assert is_card_failure(InvalidArgument("cuda"))
    assert not is_card_failure(ValueError("x"))
    assert not is_card_failure(NothingToSay("x"))

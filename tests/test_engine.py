"""KokoroEngine against a fake onnxruntime and a fake kokoro_onnx: telemetry off first, quiet start-up, the refusal of
a session that did not land on the card, what each call hands the library, and the voices listed by their initials. No
card, no model is touched."""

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


class FakeTokenizer:
    """Phonemizes as the real one does where it matters here: punctuation stays, and a segment with nothing to
    pronounce gives nothing. Anything else comes back between slashes, so a test can tell phonemes from text."""

    def phonemize(self, text, lang):
        FakeKokoro.phonemized.append((text, lang))
        if FakeKokoro.phonemes is not None:
            return FakeKokoro.phonemes
        return f"/{text}/"


class FakeKokoro:
    created: list[object] = []
    phonemized: list[tuple] = []  # what the phonemizer was given: (text, language)
    phonemes: str | None = None  # what the phonemizer answers, when a test decides it
    texts: list[str] = []
    calls: list[tuple] = []
    as_phonemes: list[bool] = []
    fail_with: Exception | None = None

    def __init__(self) -> None:
        self.tokenizer = FakeTokenizer()

    @classmethod
    def from_session(cls, session, voices_path):
        cls.created.append(session)
        return cls()

    def create(self, text, voice, speed, lang, is_phonemes=False):
        FakeKokoro.texts.append(text)
        FakeKokoro.calls.append((text, voice, speed, lang))
        FakeKokoro.as_phonemes.append(is_phonemes)
        if FakeKokoro.fail_with is not None:
            raise FakeKokoro.fail_with
        return [0.0] * 10, 24000


@pytest.fixture
def fakes(monkeypatch, tmp_path):
    def install(lands_on):
        runtime = FakeOnnxRuntime(lands_on)
        kokoro = types.ModuleType("kokoro_onnx")
        kokoro.Kokoro = FakeKokoro
        FakeKokoro.created, FakeKokoro.texts, FakeKokoro.calls, FakeKokoro.fail_with = [], [], [], None
        FakeKokoro.phonemized, FakeKokoro.phonemes, FakeKokoro.as_phonemes = [], None, []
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
        engine.speak("segredo", 1.3, "pf_dora", "pt-br")
    assert "segredo" not in str(caught.value) and caught.value.__cause__ is None and caught.value.__suppress_context__


def test_the_segment_is_phonemized_after_a_comma_so_its_first_sound_is_not_clipped(fakes):
    runtime, engine = fakes(["CUDAExecutionProvider"])
    engine.speak("criar o arquivo", 1.3, "pf_dora", "pt-br")
    engine.speak("create the file", 1.3, "af_heart", "en-us")
    assert FakeKokoro.phonemized == [(", criar o arquivo", "pt-br"), (", create the file", "en-us")]


def test_the_library_is_given_the_phonemes_and_told_they_are_phonemes(fakes):
    runtime, engine = fakes(["CUDAExecutionProvider"])
    engine.speak("criar o arquivo", 1.3, "pf_dora", "pt-br")
    assert FakeKokoro.texts == ["/, criar o arquivo/"] and FakeKokoro.as_phonemes == [True]
    assert len(FakeKokoro.phonemized) == 1  # the segment is phonemized once, here and not again by the library


@pytest.mark.parametrize("phonemes", [",", ", …", ", ()", ""])
def test_a_segment_whose_phonemes_are_only_punctuation_raises_nothing_to_say_without_its_text(fakes, phonemes):
    # The lead-in's comma is always there, so the library never finds "no phonemes" by itself: on 2026-12-23 the real
    # phonemizer gave "," for ", -" and ", …" for ", …", and the voice made 0.2 s of sound out of each.
    runtime, engine = fakes(["CUDAExecutionProvider"])
    FakeKokoro.phonemes = phonemes
    with pytest.raises(NothingToSay, match="7 characters") as caught:
        engine.speak("segredo", 1.3, "pf_dora", "pt-br")
    assert "segredo" not in str(caught.value) and FakeKokoro.texts == []


def test_each_call_is_spoken_with_the_voice_and_the_phonemizer_language_it_was_given(fakes):
    runtime, engine = fakes(["CUDAExecutionProvider"])
    engine.speak("Olá.", 1.3, "pf_dora", "pt-br")
    engine.speak("Hello there.", 1.5, "bf_emma", "en-gb")
    engine.speak("Olá de novo.", 1.3, "pm_alex", "pt-br")
    assert [call[1:] for call in FakeKokoro.calls] == [("pf_dora", 1.3, "pt-br"), ("bf_emma", 1.5, "en-gb"),
                                                       ("pm_alex", 1.3, "pt-br")]
    assert FakeKokoro.created and len(FakeKokoro.created) == 1  # one session for every voice and language


def test_the_voices_are_listed_by_their_initials_sorted_without_loading(tmp_path):
    import numpy as np

    voices = tmp_path / "voices.bin"
    with voices.open("wb") as file:
        np.savez(file, **{name: np.zeros(1) for name in ("pm_alex", "af_heart", "bm_george", "pf_dora", "af_bella",
                                                          "jf_alpha", "bf_emma", "am_adam")})
    model = tmp_path / "model.onnx"
    model.write_bytes(b"")
    engine = KokoroEngine(model, voices)
    assert engine.voices("p") == ["pf_dora", "pm_alex"]
    assert engine.voices("ab") == ["af_bella", "af_heart", "am_adam", "bf_emma", "bm_george"]
    assert not engine.loaded


@pytest.mark.parametrize("text", ["", "   ", "\n\t "])
def test_a_blank_segment_raises_nothing_to_say_without_calling_the_library(fakes, text):
    runtime, engine = fakes(["CUDAExecutionProvider"])
    with pytest.raises(NothingToSay):
        engine.speak(text, 1.3, "pf_dora", "pt-br")
    assert FakeKokoro.texts == [] and FakeKokoro.phonemized == []


def test_the_length_reported_for_a_segment_does_not_count_the_lead_in(fakes):
    runtime, engine = fakes(["CUDAExecutionProvider"])
    FakeKokoro.fail_with = ValueError("Nothing to synthesize, 'abc' produced no phonemes")
    with pytest.raises(NothingToSay, match="3 characters"):
        engine.speak("abc", 1.3, "pf_dora", "pt-br")


def test_any_other_value_error_is_left_as_it_is(fakes):
    runtime, engine = fakes(["CUDAExecutionProvider"])
    FakeKokoro.fail_with = ValueError("Speed should be between 0.5 and 2.0, got 2.4")
    with pytest.raises(ValueError, match="Speed"):
        engine.speak("x", 2.4, "pf_dora", "pt-br")


def test_which_errors_mean_the_card():
    class InvalidArgument(Exception):
        __module__ = "onnxruntime.capi.onnxruntime_pybind11_state"

    assert is_card_failure(GpuUnavailable("x"))
    assert is_card_failure(InvalidArgument("cuda"))
    assert not is_card_failure(ValueError("x"))
    assert not is_card_failure(NothingToSay("x"))

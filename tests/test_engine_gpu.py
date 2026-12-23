"""KokoroEngine on the real card and the real model files (marked gpu; never plays sound)."""

import os
from pathlib import Path

import numpy as np
import pytest

from sloth.voice.engine import SAMPLE_RATE, KokoroEngine, ModelMissing, NothingToSay

pytestmark = pytest.mark.gpu

MODELS = Path(os.environ.get("LOCALAPPDATA", "")) / "Sloth" / "models"


@pytest.fixture(scope="module")
def engine():
    engine = KokoroEngine(MODELS / "kokoro-v1.0.onnx", MODELS / "voices-v1.0.bin")
    yield engine
    engine.unload()


def test_voices_of_each_language_without_loading(engine):
    assert engine.voices("p") == ["pf_dora", "pm_alex", "pm_santa"]
    english = engine.voices("ab")
    assert len(english) == 28 and "af_heart" in english and "bf_emma" in english
    assert all(name[0] in "ab" for name in english)
    assert not engine.loaded


def test_load_puts_the_session_on_cuda(engine):
    engine.load()
    assert engine.loaded
    assert engine._kokoro.sess.get_providers()[0] == "CUDAExecutionProvider"


def test_speak_returns_float32_audio(engine):
    samples = engine.speak("Olá, tudo bem?", 1.3, "pf_dora", "pt-br")
    assert samples.dtype == np.float32
    assert len(samples) / SAMPLE_RATE > 0.3


def test_unload_then_speak_works_again(engine):
    engine.unload()
    assert not engine.loaded
    assert len(engine.speak("Olá, tudo bem?", 1.3, "pf_dora", "pt-br")) > 0
    assert engine.loaded


def test_an_english_sentence_is_said_by_the_english_voice(engine):
    samples = engine.speak("The file is saved in the settings folder.", 1.3, "af_heart", "en-us")
    assert samples.dtype == np.float32
    assert len(samples) / SAMPLE_RATE > 0.3


def test_an_english_and_a_portuguese_segment_one_after_the_other_from_the_same_session(engine):
    engine.load()
    session = engine._kokoro
    english = engine.speak("Open the settings file.", 1.3, "af_heart", "en-us")
    portuguese = engine.speak("Abra o arquivo de configurações.", 1.3, "pf_dora", "pt-br")
    british = engine.speak("Then save it.", 1.3, "bf_emma", "en-gb")
    assert engine._kokoro is session
    assert all(len(samples) / SAMPLE_RATE > 0.3 for samples in (english, portuguese, british))


def test_a_segment_with_nothing_to_pronounce_raises_nothing_to_say(engine):
    with pytest.raises(NothingToSay):
        engine.speak("-", 1.3, "pf_dora", "pt-br")  # found by probing the real voice on 2026-12-22


def test_missing_model_raises_model_missing(tmp_path):
    engine = KokoroEngine(tmp_path / "nope.onnx", MODELS / "voices-v1.0.bin")
    with pytest.raises(ModelMissing):
        engine.load()

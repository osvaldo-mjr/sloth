"""Which engine and which cutting of a reading the program gets, by the environment of the trial of a second voice."""

import pytest

from sloth import paths
from sloth.config import Settings
from sloth.speech.pacing import paced
from sloth.speech.segments import Pause, Segment
from sloth.trial import voice_and_start
from sloth.voice.engine import KokoroEngine
from sloth.voice.worker_engine import WorkerEngine


@pytest.fixture(autouse=True)
def folders(tmp_path, monkeypatch):
    monkeypatch.delenv("SLOTH_PROFILE", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))


@pytest.mark.parametrize("environ", [
    {}, {"SLOTH_VOICE_PYTHON": "python.exe"}, {"SLOTH_VOICE_WORKER": "worker.py"},
    {"SLOTH_VOICE_PYTHON": "python.exe", "SLOTH_VOICE_WORKER": ""}])
def test_without_both_variables_it_is_kokoro_and_the_segments_as_they_are(environ):
    engine, adapt = voice_and_start(environ, Settings())
    assert isinstance(engine, KokoroEngine) and engine.model_path.parent == paths.models_dir()
    segments = [Segment("Uma frase comprida, com lugar para cortar e mais de sessenta caracteres.", Pause.END)]
    assert adapt(segments) is segments


def test_with_both_it_is_the_worker_and_segments_paced_by_the_settings_of_the_moment():
    settings = Settings(speed=1.3)
    engine, adapt = voice_and_start({"SLOTH_VOICE_PYTHON": r"C:\v\python.exe", "SLOTH_VOICE_WORKER": r"C:\v\w.py"},
                                    settings)
    assert isinstance(engine, WorkerEngine)
    assert engine.command == [r"C:\v\python.exe", r"C:\v\w.py"] and engine.log == paths.voice_worker_log()
    assert not engine.loaded  # nothing is started by choosing it
    segments = [Segment("palavra simples outra coisa normal texto corrido " * 5 + "fim", Pause.END)]
    slow = adapt(segments)
    assert slow == paced(segments, 1.3, settings.pauses_ms) != segments
    settings.speed = 2.0  # changed from the tray
    fast = adapt(segments)
    assert fast == paced(segments, 2.0, settings.pauses_ms) != slow
    settings.pauses_ms["clause"] = 3000
    assert adapt(segments) == paced(segments, 2.0, settings.pauses_ms) != fast

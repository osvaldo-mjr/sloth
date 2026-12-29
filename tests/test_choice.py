"""The two engines: when the second is installed, how each is made, and what follows from the one in use."""

import pytest

from sloth import paths
from sloth.config import CHATTERBOX, KOKORO, Settings
from sloth.speech.pacing import paced
from sloth.speech.segments import Pause, Segment
from sloth.voice import choice
from sloth.voice.engine import KokoroEngine
from sloth.voice.voices import voices_for
from sloth.voice.worker_engine import WorkerEngine


@pytest.fixture(autouse=True)
def folders(tmp_path, monkeypatch):
    monkeypatch.delenv("SLOTH_PROFILE", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setattr(paths, "chatterbox_program_dir", lambda: tmp_path / "program")


def parts():
    program, weights = paths.chatterbox_program_dir(), paths.chatterbox_weights_dir()
    return [program / ".venv" / "Scripts" / "python.exe", program / "worker.py", weights / "ready",
            weights / "reference.flac"]


def install():
    for path in parts():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"")


def test_it_is_installed_only_with_its_python_its_worker_the_mark_of_its_check_and_a_clip():
    assert not choice.chatterbox_installed()
    install()
    assert choice.chatterbox_installed()
    for path in parts():
        path.unlink()
        assert not choice.chatterbox_installed(), path.name
        path.write_bytes(b"")


def test_a_recording_of_ones_own_is_a_clip_by_itself_and_comes_before_the_downloaded_one():
    install()
    own = paths.chatterbox_weights_dir() / "reference.wav"
    own.write_bytes(b"")
    assert choice.make_engine(CHATTERBOX).command[-1] == str(own)
    (paths.chatterbox_weights_dir() / "reference.flac").unlink()
    assert choice.chatterbox_installed()


def test_a_folder_that_cannot_be_made_is_a_voice_that_is_not_installed(monkeypatch):
    monkeypatch.setattr(paths, "models_dir", lambda: (_ for _ in ()).throw(PermissionError("no")))
    assert not choice.chatterbox_installed()


def test_the_second_voice_is_its_worker_started_with_its_weights_and_clip():
    install()
    engine = choice.make_engine(CHATTERBOX)
    python, worker, _ready, clip = map(str, parts())
    assert isinstance(engine, WorkerEngine) and not engine.loaded  # nothing is started by making it
    assert engine.command == [python, worker, "--weights", str(paths.chatterbox_weights_dir()), "--reference", clip]
    assert engine.log == paths.voice_worker_log()
    assert choice.make_engine(CHATTERBOX) is not engine  # one given up is never used again


def test_kokoro_is_made_from_its_two_files():
    engine = choice.make_engine(KOKORO)
    assert isinstance(engine, KokoroEngine) and engine.model_path.parent == paths.models_dir()


def test_the_engine_at_the_start_is_the_settings_unless_it_is_not_installed():
    settings = Settings(engine=CHATTERBOX)
    assert choice.engine_at_start(Settings()) == KOKORO
    assert choice.engine_at_start(settings) == KOKORO and settings.engine == CHATTERBOX
    install()
    assert choice.engine_at_start(settings) == CHATTERBOX and choice.engine_at_start(Settings()) == KOKORO


def test_each_engine_has_its_own_idle_time():
    settings = Settings(idle_minutes=2, chatterbox_idle_minutes=0.5)
    assert choice.idle_seconds(KOKORO, settings) == 120 and choice.idle_seconds(CHATTERBOX, settings) == 30


@pytest.mark.parametrize("english", ["bf_emma", ""])
def test_the_second_voice_reads_each_language_itself_whatever_kokoros_voices_are(english):
    settings = Settings(voice="pm_alex", english_voice=english)
    assert choice.reading_voices(KOKORO, settings) == voices_for("pm_alex", "pt-br", english)
    voices = choice.reading_voices(CHATTERBOX, settings)
    assert {language: voice.language for language, voice in voices.items()} == {"pt": "pt-br", "en": "en-us"}
    assert choice.detects_english(CHATTERBOX, settings) and choice.detects_english(KOKORO, settings) == bool(english)


def test_only_the_second_voices_readings_are_paced_by_the_settings_of_the_moment():
    settings = Settings(speed=2.0)
    clause = "uma parte da frase que segue adiante"
    segments = [Segment("palavra simples outra coisa normal texto corrido " * 2 + "fim.", Pause.SENTENCE),
                Segment(", ".join([clause] * 5) + ".", Pause.END)]
    assert choice.adapted(KOKORO, segments, settings) is segments
    fast = choice.adapted(CHATTERBOX, segments, settings)
    assert fast == paced(segments, 2.0, settings.pauses_ms) != segments
    settings.speed = 1.3  # changed from the tray: the sound lasts longer, so the second segment is in time whole
    assert choice.adapted(CHATTERBOX, segments, settings) == paced(segments, 1.3, settings.pauses_ms) != fast
    settings.speed = 2.0
    settings.pauses_ms["sentence"] = 3000
    assert choice.adapted(CHATTERBOX, segments, settings) == paced(segments, 2.0, settings.pauses_ms) != fast

"""The two engines Sloth reads with: whether the second is installed, how each is made, and what follows from the one
in use for a reading.

Kokoro lives in this program. Chatterbox is a program of its own in `voices/chatterbox`, installed apart, started and
spoken to by `WorkerEngine`. The engine in use is not always the setting's: with Chatterbox chosen and not installed,
Kokoro reads. So everything here that depends on it is told its name.
"""

from __future__ import annotations

from pathlib import Path

from sloth import paths
from sloth.config import CHATTERBOX, KOKORO, Settings
from sloth.models import voice_files
from sloth.speech.pacing import paced
from sloth.speech.segments import Segment
from sloth.voice.engine import Engine, KokoroEngine
from sloth.voice.voices import Voice, voices_for
from sloth.voice.worker_engine import WorkerEngine


def _python() -> Path:
    return paths.chatterbox_program_dir() / ".venv" / "Scripts" / "python.exe"


def _worker() -> Path:
    return paths.chatterbox_program_dir() / "worker.py"


def _reference_clip() -> Path:
    """The recording whose voice it speaks with: the person's own when there is one, or the downloaded one."""
    own = paths.chatterbox_weights_dir() / "reference.wav"
    return own if own.is_file() else own.with_name("reference.flac")


def chatterbox_installed() -> bool:
    """`ready` is written by the voice's own check once it has spoken on this card."""
    try:
        needed = (_python(), _worker(), paths.chatterbox_weights_dir() / "ready", _reference_clip())
        return all(path.is_file() for path in needed)
    except OSError:
        return False


def engine_at_start(settings: Settings) -> str:
    """The setting's engine, or Kokoro when that one is not installed."""
    return CHATTERBOX if settings.engine == CHATTERBOX and chatterbox_installed() else KOKORO


def make_engine(name: str) -> Engine:
    """A new engine, not loaded."""
    if name == CHATTERBOX:
        return WorkerEngine([str(_python()), str(_worker()), "--weights", str(paths.chatterbox_weights_dir()),
                             "--reference", str(_reference_clip())], paths.voice_worker_log())
    return KokoroEngine(*voice_files(paths.models_dir()))


def idle_seconds(name: str, settings: Settings) -> float:
    return 60 * (settings.chatterbox_idle_minutes if name == CHATTERBOX else settings.idle_minutes)


def reading_voices(name: str, settings: Settings) -> dict[str, Voice]:
    """The voice of each segment language. Chatterbox has one, which reads both and is told which it is reading."""
    if name == CHATTERBOX:
        return {"pt": Voice(CHATTERBOX, "pt-br"), "en": Voice(CHATTERBOX, "en-us")}
    return voices_for(settings.voice, settings.language, settings.english_voice)


def detects_english(name: str, settings: Settings) -> bool:
    """Whether a reading's English passages are told from its Portuguese ones."""
    return name == CHATTERBOX or bool(settings.english_voice)


def adapted(name: str, segments: list[Segment], settings: Settings) -> list[Segment]:
    """The segments as the engine is given them: cut to Chatterbox's pace at the speed and pauses of the moment, and
    as they are for Kokoro."""
    return paced(segments, settings.speed, settings.pauses_ms) if name == CHATTERBOX else segments

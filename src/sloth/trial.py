"""The trial of a second voice: chooses, by two environment variables, the engine and how a reading starts.

`SLOTH_VOICE_PYTHON` is the interpreter of the voice's own environment and `SLOTH_VOICE_WORKER` the script it runs.
With both set the voice is that worker, and its readings start on a short piece; without them the program is as it is
for everybody. The trial's other two variables, `SLOTH_PROFILE` and `SLOTH_PRONUNCIATIONS`, are read in `paths.py`.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping

from sloth import paths
from sloth.models import voice_files
from sloth.speech.first_piece import short_start
from sloth.speech.segments import Segment
from sloth.voice.engine import Engine, KokoroEngine
from sloth.voice.worker_engine import WorkerEngine


def voice_and_start(environ: Mapping[str, str]) -> tuple[Engine, Callable[[list[Segment]], list[Segment]]]:
    """The engine, not loaded yet, and what the segments of a reading go through before they are read."""
    python, worker = environ.get("SLOTH_VOICE_PYTHON"), environ.get("SLOTH_VOICE_WORKER")
    if python and worker:
        return WorkerEngine([python, worker], paths.voice_worker_log()), short_start
    return KokoroEngine(*voice_files(paths.models_dir())), lambda segments: segments

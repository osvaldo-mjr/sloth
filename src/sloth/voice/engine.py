"""Turns text into audio samples with the Kokoro neural voice on the NVIDIA card, and gives the video memory back on request."""

from __future__ import annotations

import gc
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    import numpy as np

SAMPLE_RATE = 24000

# The model shortens the first sound of whatever it is given. Measured on 2026-12-22 with pf_dora at speed 1.3: the /k/ of
# "criar" lasts 10 ms when the word opens a segment and 40 ms inside a sentence; the "a" of "avisar" fades in over 60 ms
# instead of 20. A comma and a space in front restores both to what they are inside a sentence, adds about 20 ms, and
# the silence it produces is removed by the library's own trim. ". " and "— " delayed the start by up to 100 ms; "… "
# produced a stray sound.
LEAD_IN = ", "


class GpuUnavailable(RuntimeError):
    """The session did not end up on CUDAExecutionProvider."""


class ModelMissing(RuntimeError):
    """A model file is not there."""


class NothingToSay(ValueError):
    """The voice found nothing it could pronounce in a segment. It never carries the segment's text."""


def is_card_failure(error: BaseException) -> bool:
    """True for an error that means the card could not be used: GpuUnavailable, or anything onnxruntime raised."""
    if isinstance(error, GpuUnavailable):
        return True
    return any(cls.__module__.split(".")[0] == "onnxruntime" for cls in type(error).__mro__)


class Engine(Protocol):
    voice: str

    @property
    def loaded(self) -> bool: ...

    def load(self) -> None: ...

    def unload(self) -> None: ...

    def speak(self, text: str, speed: float) -> "np.ndarray": ...

    def voices(self) -> list[str]: ...


class KokoroEngine:
    def __init__(self, model_path: Path, voices_path: Path, voice: str = "pf_dora", language: str = "pt-br") -> None:
        self.model_path = Path(model_path)
        self.voices_path = Path(voices_path)
        self.voice = voice
        self.language = language
        self._kokoro = None

    @property
    def loaded(self) -> bool:
        return self._kokoro is not None

    def _check_files(self) -> None:
        for path in (self.model_path, self.voices_path):
            if not path.exists():
                raise ModelMissing(str(path))

    def load(self) -> None:
        if self._kokoro is not None:
            return
        self._check_files()
        import onnxruntime

        # Official builds send usage events to Microsoft unless told not to; nothing else may touch the library first.
        # The library's own note says one start-up event may still precede this call.
        onnxruntime.disable_telemetry_events()
        from kokoro_onnx import Kokoro

        # Only errors reach a console: the start-up warnings (Memcpy nodes, ScatterND) read like a failure and are not.
        onnxruntime.set_default_logger_severity(3)
        options = onnxruntime.SessionOptions()
        options.log_severity_level = 3
        onnxruntime.preload_dlls()
        session = onnxruntime.InferenceSession(
            str(self.model_path),
            sess_options=options,
            providers=[("CUDAExecutionProvider", {"arena_extend_strategy": "kSameAsRequested"}), "CPUExecutionProvider"],
        )
        if session.get_providers()[0] != "CUDAExecutionProvider":
            del session
            gc.collect()
            raise GpuUnavailable("the model session is not on CUDAExecutionProvider")
        self._kokoro = Kokoro.from_session(session, str(self.voices_path))

    def unload(self) -> None:
        self._kokoro = None
        gc.collect()

    def speak(self, text: str, speed: float) -> "np.ndarray":
        import numpy as np

        if not text.strip():
            raise NothingToSay("a segment of no visible characters has nothing to say")
        self.load()
        try:
            samples, _rate = self._kokoro.create(LEAD_IN + text, voice=self.voice, speed=speed, lang=self.language)
        except ValueError as error:
            if str(error).startswith("Nothing to synthesize"):
                # kokoro-onnx quotes the segment in its message; the text read never travels further than here.
                raise NothingToSay(f"a segment of {len(text)} characters produced no phonemes") from None
            raise
        return np.asarray(samples, dtype=np.float32)

    def voices(self) -> list[str]:
        import numpy as np

        self._check_files()
        initial = self.language[0]
        with np.load(self.voices_path) as archive:
            return sorted(name for name in archive.files if name.startswith(initial))

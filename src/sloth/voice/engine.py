"""Turns text into audio samples with the Kokoro neural voice on the NVIDIA card, and gives the video memory back on request."""

from __future__ import annotations

import gc
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    import numpy as np

SAMPLE_RATE = 24000


class GpuUnavailable(RuntimeError):
    """The session did not end up on CUDAExecutionProvider."""


class ModelMissing(RuntimeError):
    """A model file is not there."""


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
        from kokoro_onnx import Kokoro

        onnxruntime.preload_dlls()
        session = onnxruntime.InferenceSession(
            str(self.model_path),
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

        self.load()
        samples, _rate = self._kokoro.create(text, voice=self.voice, speed=speed, lang=self.language)
        return np.asarray(samples, dtype=np.float32)

    def voices(self) -> list[str]:
        import numpy as np

        self._check_files()
        initial = self.language[0]
        with np.load(self.voices_path) as archive:
            return sorted(name for name in archive.files if name.startswith(initial))

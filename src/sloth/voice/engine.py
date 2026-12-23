"""Turns text into audio samples with the Kokoro neural voice on the NVIDIA card, and gives the video memory back on request.

One loaded session serves every voice and language: the voice and the phonemizer's language arrive with each call, so
the engine holds no current voice and an English segment after a Portuguese one costs no second model.
"""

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
#
# English keeps the same lead-in, measured on 2026-12-23 with af_heart and en-us at speed 1.3, synthesized to arrays and
# never played. The measure was the first sound: from the first 1 ms frame above 1% of the loudest one to the first
# voiced frame. With ", " it was longer in 9 of 10 sentences and never shorter: "Create" 69 to 79 ms, "Check" 73 to 87,
# "Keep" 46 to 56, "Copy" 51 to 57, "Today" 44 to 49, "Please" 55 to 59, "Save" 84 to 85, and the vowels "Open" 9 to 17,
# "Add" 14 to 26, "All" 18 to 25. The segments came out 21 ms longer at the median (from 21 ms shorter to 64 longer),
# the comma phonemized as nothing but a comma, and the library's trim was found not to clip the first sound either way.
# That measure is not the one of 2026-12-22: on pf_dora it gave "criar" 45 ms alone and 39 with the comma, so the two
# days' figures are not to be compared, only each day's two columns.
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
    @property
    def loaded(self) -> bool: ...

    def load(self) -> None: ...

    def unload(self) -> None: ...

    def speak(self, text: str, speed: float, voice: str, language: str) -> "np.ndarray": ...

    def voices(self, initials: str) -> list[str]: ...


class KokoroEngine:
    def __init__(self, model_path: Path, voices_path: Path) -> None:
        self.model_path = Path(model_path)
        self.voices_path = Path(voices_path)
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

    def speak(self, text: str, speed: float, voice: str, language: str) -> "np.ndarray":
        """`text` said by `voice`, with the phonemizer reading it as `language` ("pt-br", "en-us", "en-gb")."""
        import numpy as np

        if not text.strip():
            raise NothingToSay("a segment of no visible characters has nothing to say")
        self.load()
        # The segment is phonemized here and not by the library, which is then handed the phonemes: with the lead-in's
        # comma in front, the library always finds something and never says "nothing to synthesize" by itself. On
        # 2026-12-23 it made 0.2 s of sound out of ", -", whose phonemes are "," alone. A sound is a letter of the
        # phonetic alphabet; punctuation is not one.
        phonemes = self._kokoro.tokenizer.phonemize(LEAD_IN + text, language)
        if not any(character.isalpha() for character in phonemes):
            raise NothingToSay(f"a segment of {len(text)} characters produced no phonemes")
        try:
            samples, _rate = self._kokoro.create(phonemes, voice=voice, speed=speed, lang=language, is_phonemes=True)
        except ValueError as error:
            if str(error).startswith("Nothing to synthesize"):
                # kokoro-onnx quotes the segment in its message; the text read never travels further than here.
                raise NothingToSay(f"a segment of {len(text)} characters produced no phonemes") from None
            raise
        return np.asarray(samples, dtype=np.float32)

    def voices(self, initials: str) -> list[str]:
        """The voices whose names start with one of the letters of `initials`, sorted: a voice's first letter is its
        language ("p" Portuguese, "a" American, "b" British). Read from the voices file, without loading the model."""
        import numpy as np

        self._check_files()
        with np.load(self.voices_path) as archive:
            return sorted(name for name in archive.files if name[:1] and name[0] in initials)

# SPDX-License-Identifier: GPL-3.0-only
"""The conversation with Sloth: reads one request a line, has it spoken, and writes the answer.

- Once the voice is loaded: `{"ready": true, "sample_rate": 24000}`. If it cannot load: `{"error": "..."}`, and it ends.
- A request is a line of JSON: `{"text": "...", "language": "pt" or "en", "speed": 0.5 to 2.0}`.
- Its answer is the line `{"samples": N}` and then N little-endian float32 samples, or a line
  `{"error": "...", "kind": "nothing_to_say" or "failed"}` with no samples after it.
- It ends when there is nothing more to read.

The voice is handed in, so nothing here imports PyTorch.
"""

import json
import sys
import traceback
from collections.abc import Callable, Iterable
from typing import BinaryIO

from capricore.inference import SpeechGenerationLimit
from errors import NothingToSay

SAMPLE_RATE = 24000
LANGUAGES = ("pt", "en")
SLOWEST, FASTEST = 0.5, 2.0

Speak = Callable[[str, str, float], "numpy.ndarray"]  # noqa: F821 (text, language, speed) to float32 samples


def run(load: Callable[[], Speak], requests: Iterable[bytes], answers: BinaryIO) -> int:
    """The whole conversation. Returns the exit code of the process."""
    try:
        speak = load()
    except Exception as error:
        report(error)
        speak = None
    if speak is None:
        _write(answers, {"error": "the voice could not be loaded"})
        return 1
    _write(answers, {"ready": True, "sample_rate": SAMPLE_RATE})
    for line in requests:
        if line.strip():
            # Written out here, where no error is being handled: were Sloth gone, Python would print that error's
            # message along with the broken pipe's.
            _write(answers, *_answer(speak, line))
    return 0


def say(speak: Speak, text: str, language: str, speed: float):
    """`speak`, asked a second time when the model ran on without ending: the tokens are drawn anew."""
    try:
        return speak(text, language, speed)
    except SpeechGenerationLimit:
        return speak(text, language, speed)


def report(error: BaseException) -> None:
    """Where the error came from and its type, to stderr. Never its message: a library may quote the text in it."""
    traceback.print_tb(error.__traceback__)
    print(type(error).__name__, file=sys.stderr, flush=True)


def _answer(speak: Speak, line: bytes) -> tuple[dict, bytes]:
    try:
        request = json.loads(line.decode("utf-8"))
        text, language, speed = str(request["text"]), str(request["language"]), float(request["speed"])
        if language not in LANGUAGES or not SLOWEST <= speed <= FASTEST:
            raise ValueError("a language or a speed this voice does not have")
        if not any(character.isalnum() for character in text):
            raise NothingToSay
        sound = say(speak, text, language, speed).astype("<f4").tobytes()
    except NothingToSay:
        return {"error": "nothing to say", "kind": "nothing_to_say"}, b""
    except Exception as error:
        report(error)
        return {"error": type(error).__name__, "kind": "failed"}, b""
    return {"samples": len(sound) // 4}, sound


def _write(answers: BinaryIO, head: dict, sound: bytes = b"") -> None:
    answers.write(json.dumps(head).encode("utf-8") + b"\n" + sound)
    answers.flush()

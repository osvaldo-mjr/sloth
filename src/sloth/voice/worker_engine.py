"""An `Engine` whose voice is another process: starts it, sends it one segment at a time over its stdin, reads the
samples from its stdout, and ends it when it is unloaded or stops making sense.

It is for a voice that cannot live in this program's environment, so nothing of the voice is imported here. The worker
writes one line of JSON when it is ready, `{"ready": true, "sample_rate": 24000}`. A request is one line of JSON,
`{"text", "language", "speed"}`; its answer is `{"samples": N}` and then N little-endian float32 samples, or
`{"error", "kind"}` and nothing after it. Closing the worker's stdin ends it. What it writes to stderr goes to a log
file of its own.

`give_up` and `loaded` may be called from any thread at any time. The rest has no lock of its own: `Reader` makes every
call to `load`, `speak` and `unload` while holding its one engine lock, so they never overlap, whichever thread each
comes from; its idle unload does nothing when the lock is taken rather than wait. Whoever else uses this engine owes it
the same. A load holds that lock for as long as the voice takes to be ready, which `give_up` cuts short.

The worker's own message may quote the text, so it is never raised nor logged: only its kind, and lengths.
"""

from __future__ import annotations

import contextlib
import json
import logging
import subprocess
import threading
import time
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import TYPE_CHECKING

from sloth.speech.number_words import numbers_in_words
from sloth.voice.engine import SAMPLE_RATE, NothingToSay

if TYPE_CHECKING:
    import numpy as np

# Seconds. A worker that hangs would hold the reader's engine lock for good, and Quit waits for that lock.
ANSWER_TIMEOUT = 120
GOODBYE = 3  # what a worker is given to leave by itself once its stdin is closed
_SAMPLE_BYTES = 4
_log = logging.getLogger(__name__)


class WorkerFailed(RuntimeError):
    """The worker could not start, or did not answer as it should. It never carries the text or the worker's message."""


class WorkerEngine:
    def __init__(self, command: Sequence[str], log: Path, ready_timeout: float = 180) -> None:
        self.command = list(command)
        self.log = Path(log)
        self.ready_timeout = ready_timeout
        self._process: subprocess.Popen | None = None  # set only once it has said it is ready
        self._start = threading.Lock()  # guards the two below; held to start a process, never to wait for one
        self._starting: subprocess.Popen | None = None  # from its start until it is ready or has failed
        self._given_up = False

    @property
    def loaded(self) -> bool:
        process = self._process  # read once: another thread may be unloading it
        return process is not None and process.poll() is None

    def load(self) -> None:
        if self.loaded:
            return
        self.unload()  # one that died by itself leaves its pipes open
        try:
            with self._start, open(self.log, "ab") as errors:
                if self._given_up:
                    raise WorkerFailed("the voice worker is no longer wanted")
                process = subprocess.Popen(self.command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=errors,
                                           creationflags=subprocess.CREATE_NO_WINDOW)
                self._starting = process
        except OSError as error:
            raise WorkerFailed(f"the voice worker could not be started: {type(error).__name__}") from None
        try:
            with _killed_after(self.ready_timeout, process):
                message = _message(process)
            if message.get("ready") is not True:
                raise WorkerFailed("the voice worker said it could not load")
            if message.get("sample_rate") != SAMPLE_RATE:
                raise WorkerFailed("the voice worker speaks at another sample rate")
        except Exception as error:
            _end(process, 0)
            raise _failure(error) from None
        finally:
            with self._start:
                self._starting = None
        self._process = process

    def give_up(self) -> None:
        """For an engine that will not be used again. From any thread, without the reader's lock: a worker being
        started is ended, so the `load` waiting for it fails at once, and none is started from here on. One that is
        ready is left for `unload`."""
        with self._start:
            self._given_up = True
            if self._starting is not None:
                self._starting.kill()

    def unload(self) -> None:
        process, self._process = self._process, None
        if process is not None:
            _end(process, GOODBYE)

    def speak(self, text: str, speed: float, voice: str, language: str) -> "np.ndarray":
        """`text` in the worker's one voice, so `voice` is not used. `language` is the phonemizer's ("pt-br", "en-us",
        "en-gb"), of which the worker is told the first two letters."""
        if not text.strip():
            raise NothingToSay("a segment of no visible characters has nothing to say")
        self.load()
        language = language[:2]
        request = {"text": numbers_in_words(text) if language == "pt" else text, "language": language, "speed": speed}
        began = time.perf_counter()
        try:
            samples = self._ask(request, len(text))
        except NothingToSay:
            raise
        except Exception as error:
            process, self._process = self._process, None
            _end(process, 0)
            raise _failure(error) from None
        # The figures of `speech/pacing.py` are measured from these lines: their shape is read by a program.
        _log.info("voice worker: %d characters, %.2f s for %.2f s of sound",
                  len(text), time.perf_counter() - began, len(samples) / SAMPLE_RATE)
        return samples

    def _ask(self, request: dict, length: int) -> "np.ndarray":
        """`length` is the segment's, for the errors to say."""
        import numpy as np

        process = self._process
        with _killed_after(ANSWER_TIMEOUT, process):
            process.stdin.write(json.dumps(request).encode("utf-8") + b"\n")
            process.stdin.flush()
            message = _message(process)
            if "error" in message:
                if message.get("kind") == "nothing_to_say":
                    raise NothingToSay(f"a segment of {length} characters gave the voice worker nothing to say")
                raise WorkerFailed(f"the voice worker failed on a segment of {length} characters")
            count = message.get("samples")
            if type(count) is not int or count < 0:
                raise WorkerFailed("the voice worker gave no number of samples")
            sound = process.stdout.read(count * _SAMPLE_BYTES)
        if len(sound) != count * _SAMPLE_BYTES:
            raise WorkerFailed(f"the voice worker gave {len(sound)} bytes of {count * _SAMPLE_BYTES}")
        return np.frombuffer(sound, dtype="<f4").astype(np.float32)  # a copy: the bytes cannot be written to

    def voices(self, initials: str) -> list[str]:
        """None to choose from: the worker has one voice."""
        return []


def _message(process: subprocess.Popen) -> dict:
    """The next line the worker writes, as the object it holds."""
    line = process.stdout.readline()
    if not line:
        raise WorkerFailed("the voice worker ended without answering")
    message = json.loads(line)
    if not isinstance(message, dict):
        raise WorkerFailed("the voice worker's answer is no object")
    return message


def _failure(error: Exception) -> WorkerFailed:
    """Any other error by its type alone: that of a line that is no JSON holds the line."""
    if isinstance(error, WorkerFailed):
        return error
    return WorkerFailed(f"the voice worker's answer could not be read: {type(error).__name__}")


@contextlib.contextmanager
def _killed_after(seconds: float, process: subprocess.Popen) -> Iterator[None]:
    """A read of a Windows pipe cannot time out by itself: killing the process at the other end ends the read."""
    timer = threading.Timer(seconds, process.kill)
    timer.daemon = True
    timer.start()
    try:
        yield
    finally:
        timer.cancel()


def _end(process: subprocess.Popen, patience: float) -> None:
    """Closes the worker's stdin, gives it `patience` seconds to leave, and kills it if it did not. Never raises."""
    try:
        with contextlib.suppress(OSError):  # what was left to send has nobody to read it
            process.stdin.close()
        try:
            process.wait(patience)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(GOODBYE)
        process.stdout.close()
    except Exception as error:
        _log.warning("the voice worker could not be ended cleanly: %s", type(error).__name__)

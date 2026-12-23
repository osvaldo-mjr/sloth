"""Plays samples (and silences) through the sound device in short blocks, so a stop from any thread, for good or for a
pause, cuts the sound within 0.1 s and gives the device back."""

from __future__ import annotations

import threading
from typing import Any, Callable

import numpy as np

from sloth.voice.engine import SAMPLE_RATE

BLOCK = 2400


def _open_device_stream(sample_rate: int) -> Any:
    import sounddevice

    stream = sounddevice.OutputStream(samplerate=sample_rate, channels=1, dtype="float32")
    stream.start()
    return stream


class Player:
    def __init__(self, sample_rate: int = SAMPLE_RATE, open_stream: Callable[[int], Any] | None = None) -> None:
        self._rate = sample_rate
        self._open = open_stream or _open_device_stream
        self._stream: Any = None
        self._writing = False  # a write is in flight on self._stream; guarded by _lock
        self._lock = threading.Lock()
        self._stopped = threading.Event()

    def _acquire(self) -> Any:
        """The stream to write the next block to, opened when needed; None when a stop has been seen."""
        with self._lock:
            if self._stopped.is_set():
                return None
            if self._stream is not None:
                self._writing = True
                return self._stream
        stream = self._open(self._rate)  # outside the lock: opening a device is slow and a stop must not wait for it
        with self._lock:
            if not self._stopped.is_set():
                self._stream = stream
                self._writing = True
                return stream
        self._discard(stream)
        return None

    def _release(self, stream: Any, failed: bool) -> None:
        """The write is over. The writer closes the stream when it failed or when stop detached it meanwhile."""
        with self._lock:
            self._writing = False
            detached = self._stream is not stream
            if failed and not detached:
                self._stream = None
        if failed or detached:
            self._discard(stream)

    @staticmethod
    def _discard(stream: Any) -> None:
        for step in (stream.abort, stream.close):
            try:
                step()
            except Exception:
                pass

    def _write(self, samples: np.ndarray) -> bool:
        samples = np.ascontiguousarray(samples, dtype=np.float32)
        for start in range(0, len(samples), BLOCK):
            stream = self._acquire()
            if stream is None:
                return False
            try:
                stream.write(samples[start : start + BLOCK].reshape(-1, 1))
            except Exception:
                self._release(stream, failed=True)
                if self._stopped.is_set():
                    return False
                raise
            self._release(stream, failed=False)
        return not self._stopped.is_set()

    def play(self, samples: np.ndarray) -> bool:
        return self._write(samples)

    def silence(self, ms: int) -> bool:
        return self._write(np.zeros(self._rate * ms // 1000, dtype=np.float32))

    def _detach(self) -> None:
        """Take the stream away from the writer and abort it; close it here only when no write is in flight."""
        with self._lock:
            stream, self._stream = self._stream, None
            writing = self._writing
        if stream is None:
            return
        try:
            stream.abort()
        except Exception:
            pass
        if not writing:
            try:
                stream.close()
            except Exception:
                pass

    def stop(self) -> None:
        self._stopped.set()
        self._detach()

    def resume(self) -> None:
        """Lets the next write sound again, on a fresh stream. Called by the thread that writes, once its cut write has
        returned. A resume while that write is still in flight lets it carry on from the middle of its samples, or
        raises the abort's error out of it as if the device had failed."""
        self._stopped.clear()

    def close(self) -> None:
        """Gives the sound device back at once, dropping what it still holds. A later play opens a fresh stream."""
        self._detach()

    def drain(self) -> None:
        """Gives the sound device back once what was written has been heard: the stream is stopped, which waits for its
        buffer to play out, then closed. A stream another thread is writing to is left to that writer. A later play
        opens a fresh stream, on whatever device is the default by then."""
        with self._lock:
            if self._writing:
                return
            stream, self._stream = self._stream, None
        if stream is None:
            return
        for step in (stream.stop, stream.close):
            try:
                step()
            except Exception:
                pass

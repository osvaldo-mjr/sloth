"""Plays samples (and silences) through the sound device in short blocks, so a stop from any thread cuts the sound within 0.1 s."""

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
        self._lock = threading.Lock()
        self._stopped = threading.Event()

    def _stream_or_open(self) -> Any:
        with self._lock:
            if self._stream is None:
                self._stream = self._open(self._rate)
            return self._stream

    def _write(self, samples: np.ndarray) -> bool:
        samples = np.ascontiguousarray(samples, dtype=np.float32)
        for start in range(0, len(samples), BLOCK):
            if self._stopped.is_set():
                return False
            stream = self._stream_or_open()
            try:
                stream.write(samples[start : start + BLOCK].reshape(-1, 1))
            except Exception:
                if self._stopped.is_set():
                    return False
                raise
        return not self._stopped.is_set()

    def play(self, samples: np.ndarray) -> bool:
        return self._write(samples)

    def silence(self, ms: int) -> bool:
        return self._write(np.zeros(self._rate * ms // 1000, dtype=np.float32))

    def stop(self) -> None:
        self._stopped.set()
        with self._lock:
            stream, self._stream = self._stream, None
        if stream is not None:
            try:
                stream.abort()
            except Exception:
                pass
            try:
                stream.close()
            except Exception:
                pass

    def resume(self) -> None:
        self._stopped.clear()

    def close(self) -> None:
        self.stop()

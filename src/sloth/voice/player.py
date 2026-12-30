"""Plays samples (and silences) through the sound device in short blocks, so a stop from any thread, for good or for a
pause, is seen within one block; what the device already holds is then heard out and the device is given back: 222 to
254 ms from the stop, timed over four stops of a stream of silence on a USB headset on 2026-12-30.

A stream is only ever touched by one thread at a time. A stop used to abort the stream from its own thread while the
reading's thread was inside a write, and at every stop the person heard a deafening noise in a USB headset (reported
on 2026-12-30). The library does not allow it, and on Windows its abort does not even end that write: it resets the
device while the write goes on queueing sound, and the writer then reset it again and closed it. So a stop only marks
the stream as no longer wanted; the thread that is writing ends it when its write returns, and a stream nobody is
writing to is ended by whoever takes it away.

A stream is ended by stopping it, which is how a reading that ends by itself has always given the device back. An
abort is kept for a stream whose write failed."""

from __future__ import annotations

import threading
from typing import Any, Callable

import numpy as np

from sloth.voice.engine import SAMPLE_RATE

BLOCK = 1200  # 0.05 s: the longest a stop waits for the write in flight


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
        self._end(stream)
        return None

    def _release(self, stream: Any, failed: bool) -> None:
        """The write is over. The writer drops the stream when the write failed, and ends it when a stop detached it
        meanwhile."""
        with self._lock:
            self._writing = False
            detached = self._stream is not stream
            if failed and not detached:
                self._stream = None
        if failed:
            self._discard(stream)
        elif detached:
            self._end(stream)

    @staticmethod
    def _end(stream: Any) -> None:
        """Stops the stream, which waits for what it holds to be heard, and closes it. Only for a stream no other
        thread can reach."""
        for step in (stream.stop, stream.close):
            try:
                step()
            except Exception:
                pass

    @staticmethod
    def _discard(stream: Any) -> None:
        """For a stream whose write failed: there is nothing to hear out, and stopping it could wait on a dead device."""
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
        """Take the stream away from the writer. One inside a write is left alone: its writer ends it when that write
        returns. One nobody is writing to is ended here, and no writer can reach it any more."""
        with self._lock:
            stream, self._stream = self._stream, None
            writing = self._writing
        if stream is not None and not writing:
            self._end(stream)

    def stop(self) -> None:
        self._stopped.set()
        self._detach()

    def resume(self) -> None:
        """Lets the next write sound again, on a fresh stream. Called by the thread that writes, once its cut write has
        returned. A resume while that write is still in flight lets it carry on from the middle of its samples."""
        self._stopped.clear()

    def close(self) -> None:
        """Gives the sound device back, as a stop does, without stopping the player: a later play opens a fresh
        stream."""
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

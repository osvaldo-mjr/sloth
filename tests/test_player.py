"""Player against a fake stream: block size, stop from another thread, silence length, a fresh stream after resume.

The fake behaves as the real one was read to behave on Windows (PortAudio's WMME `AbortStream` and `WriteStream`): an
abort from another thread does not end a write that is in flight. It notes which thread made each call, because the
rule the player keeps is that a stream is only ever touched by one thread at a time."""

import threading
import time

import numpy as np

from sloth.voice.player import Player


class FakeStream:
    def __init__(self, gate=None):
        self.blocks = []
        self.aborted = False
        self.closed = False
        self.gate = gate
        self.written = threading.Event()
        self.order = []  # "stop", "abort", "close", as they were called
        self.threads = []  # the thread of each of those calls
        self.in_write = False
        self.touched_in_write = []  # calls that landed while a write was in flight

    def _note(self, call):
        self.order.append(call)
        self.threads.append(threading.get_ident())
        if self.in_write:
            self.touched_in_write.append(call)

    def write(self, block):
        self.blocks.append(block.copy())
        self.in_write = True
        self.written.set()
        try:
            if self.gate is not None:
                self.gate.wait(2)
        finally:
            self.in_write = False

    def stop(self):
        self._note("stop")  # sounddevice's stop waits for what is buffered to be heard

    def abort(self):
        self._note("abort")
        self.aborted = True

    def close(self):
        self._note("close")
        self.closed = True


def make(gate=None):
    streams = []

    def open_stream(rate):
        streams.append(FakeStream(gate))
        return streams[-1]

    return Player(open_stream=open_stream), streams


def test_writes_in_blocks_of_at_most_1200_samples():
    player, streams = make()
    assert player.play(np.ones(6000, dtype=np.float32)) is True
    sizes = [len(b) for b in streams[0].blocks]
    assert sizes == [1200, 1200, 1200, 1200, 1200]
    assert len(streams) == 1


def test_stop_from_another_thread_makes_play_return_false_within_one_block():
    gate = threading.Event()
    player, streams = make(gate)
    result = []
    thread = threading.Thread(target=lambda: result.append(player.play(np.ones(24000, dtype=np.float32))))
    thread.start()
    end = time.monotonic() + 2
    while not (streams and streams[0].written.is_set()) and time.monotonic() < end:
        time.sleep(0.005)
    assert streams and streams[0].written.is_set()
    player.stop()
    gate.set()  # the write in flight returns by itself: nothing cuts it
    thread.join(2)
    assert not thread.is_alive()
    assert result == [False]
    assert len(streams[0].blocks) == 1


def test_a_stop_leaves_a_stream_inside_a_write_alone_and_its_writer_ends_it_once_the_write_returns():
    # The report of 2026-12-30: a deafening noise in the headset at every stop. The stop used to abort the stream from
    # its own thread while the reading's thread was still writing to it.
    gate = threading.Event()
    player, streams = make(gate)
    result = []
    thread = threading.Thread(target=lambda: result.append(player.play(np.ones(24000, dtype=np.float32))))
    thread.start()
    assert wait_written(streams)
    player.stop()
    assert streams[0].order == []  # not aborted, not stopped, not closed: a write is in flight
    gate.set()
    thread.join(2)
    assert result == [False]
    assert streams[0].order == ["stop", "close"]  # what was written is heard out, as at the end of a reading
    assert streams[0].threads == [thread.ident, thread.ident]
    assert streams[0].touched_in_write == []


def test_a_stop_with_no_write_in_flight_ends_the_stream_itself_and_never_aborts_it():
    player, streams = make()
    player.play(np.ones(100, dtype=np.float32))
    player.stop()
    assert streams[0].order == ["stop", "close"]


def test_silence_350_writes_8400_zero_samples():
    player, streams = make()
    assert player.silence(350) is True
    data = np.concatenate(streams[0].blocks)
    assert len(data) == 8400
    assert not data.any()


def test_stopped_player_plays_nothing_until_resume_then_opens_a_new_stream():
    player, streams = make()
    player.play(np.ones(100, dtype=np.float32))
    player.stop()
    assert player.play(np.ones(100, dtype=np.float32)) is False
    assert player.silence(10) is False
    assert len(streams) == 1
    player.resume()
    assert player.play(np.ones(100, dtype=np.float32)) is True
    assert len(streams) == 2
    assert streams[0].closed


def test_samples_a_stop_cut_are_played_again_from_their_first_sample_on_a_fresh_stream_after_resume():
    # What a pause relies on: the cut write gives the device back, and the same samples played again start over.
    gate = threading.Event()
    player, streams = make(gate)
    samples = np.arange(24000, dtype=np.float32)
    result = []
    thread = threading.Thread(target=lambda: result.append(player.play(samples)))
    thread.start()
    assert wait_written(streams)
    player.stop()
    gate.set()
    thread.join(2)
    assert result == [False] and streams[0].closed and not streams[0].aborted
    player.resume()
    streams_after = len(streams)
    assert player.play(samples) is True
    assert len(streams) == streams_after + 1
    assert np.array_equal(np.concatenate(streams[-1].blocks).ravel(), samples)


def wait_written(streams):
    end = time.monotonic() + 2
    while not (streams and streams[0].written.is_set()) and time.monotonic() < end:
        time.sleep(0.005)
    return bool(streams) and streams[0].written.is_set()


def test_a_device_error_raises_out_of_play():
    def open_stream(rate):
        raise OSError("no device")

    player = Player(open_stream=open_stream)
    try:
        player.play(np.ones(10, dtype=np.float32))
    except OSError:
        pass
    else:
        raise AssertionError("expected OSError")


class BrokenStream(FakeStream):
    def write(self, block):
        self.blocks.append(block.copy())
        raise OSError("device lost")


def test_a_write_error_discards_the_dead_stream_and_the_next_play_opens_a_fresh_one():
    streams = []

    def open_stream(rate):
        streams.append(BrokenStream() if not streams else FakeStream())
        return streams[-1]

    player = Player(open_stream=open_stream)
    try:
        player.play(np.ones(100, dtype=np.float32))
    except OSError:
        pass
    else:
        raise AssertionError("expected OSError")
    assert streams[0].order == ["abort", "close"]  # a stream whose write failed is dropped, not heard out
    assert player.play(np.ones(100, dtype=np.float32)) is True
    assert len(streams) == 2 and len(streams[1].blocks) == 1


def test_stop_does_not_close_a_stream_that_is_inside_a_write():
    gate = threading.Event()
    player, streams = make(gate)
    result = []
    thread = threading.Thread(target=lambda: result.append(player.play(np.ones(24000, dtype=np.float32))))
    thread.start()
    assert streams or streams == []
    end = time.monotonic() + 2
    while not (streams and streams[0].written.is_set()) and time.monotonic() < end:
        time.sleep(0.005)
    streams[0].gate = threading.Event()  # keep the write blocked until we say so
    streams[0].written.clear()
    gate.set()  # let the first write return; the second one blocks on the new gate
    assert streams[0].written.wait(2)
    player.stop()
    assert not streams[0].closed  # a write is in flight: the writer closes it, not stop
    streams[0].gate.set()
    thread.join(2)
    assert not thread.is_alive() and result == [False]
    assert streams[0].closed


def test_a_stop_during_the_opening_of_the_stream_writes_nothing_and_leaves_nothing_open():
    streams = []
    holder = {}

    def open_stream(rate):
        streams.append(FakeStream())
        holder["player"].stop()  # lands after the stopped check, before the stream is in use
        return streams[-1]

    player = Player(open_stream=open_stream)
    holder["player"] = player
    assert player.play(np.ones(100, dtype=np.float32)) is False
    assert streams[0].blocks == []
    assert streams[0].closed


def test_drain_lets_the_buffered_sound_play_out_then_closes():
    streams = []
    player = Player(open_stream=lambda rate: streams.append(FakeStream()) or streams[-1])
    player.play(np.ones(100, dtype=np.float32))
    player.drain()
    assert streams[0].order == ["stop", "close"]  # never abort: that drops what the device still holds
    assert player.play(np.ones(10, dtype=np.float32)) is True and len(streams) == 2  # the next one opens afresh


def test_drain_with_nothing_open_does_nothing():
    player, streams = make()
    player.drain()
    assert streams == []


def test_drain_leaves_a_stream_that_another_thread_is_writing_to():
    gate = threading.Event()
    streams = []
    player = Player(open_stream=lambda rate: streams.append(FakeStream(gate)) or streams[-1])
    thread = threading.Thread(target=lambda: player.play(np.ones(100, dtype=np.float32)))
    thread.start()
    end = time.monotonic() + 2
    while not (streams and streams[0].written.is_set()) and time.monotonic() < end:
        time.sleep(0.005)
    player.drain()
    assert streams[0].order == []
    gate.set()
    thread.join(2)


def test_play_after_close_opens_a_fresh_stream():
    player, streams = make()
    player.play(np.ones(10, dtype=np.float32))
    player.close()
    assert streams[0].order == ["stop", "close"]
    assert player.play(np.ones(10, dtype=np.float32)) is True
    assert len(streams) == 2

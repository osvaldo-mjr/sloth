"""Player against a fake stream: block size, stop from another thread, silence length, a fresh stream after resume."""

import threading

import numpy as np

from sloth.voice.player import Player


class FakeStream:
    def __init__(self, gate=None):
        self.blocks = []
        self.aborted = False
        self.closed = False
        self.gate = gate
        self.written = threading.Event()

    def write(self, block):
        if self.aborted:
            raise RuntimeError("stream aborted")
        self.blocks.append(block.copy())
        self.written.set()
        if self.gate is not None:
            self.gate.wait(2)

    def abort(self):
        self.aborted = True
        if self.gate is not None:
            self.gate.set()

    def close(self):
        self.closed = True


def make(gate=None):
    streams = []

    def open_stream(rate):
        streams.append(FakeStream(gate))
        return streams[-1]

    return Player(open_stream=open_stream), streams


def test_writes_in_blocks_of_at_most_2400_samples():
    player, streams = make()
    assert player.play(np.ones(6000, dtype=np.float32)) is True
    sizes = [len(b) for b in streams[0].blocks]
    assert sizes == [2400, 2400, 1200]
    assert len(streams) == 1


def test_stop_from_another_thread_makes_play_return_false_within_one_block():
    gate = threading.Event()
    player, streams = make(gate)
    result = []
    thread = threading.Thread(target=lambda: result.append(player.play(np.ones(24000, dtype=np.float32))))
    thread.start()
    deadline = threading.Event()
    while not (streams and streams[0].written.is_set()):
        deadline.wait(0.005)
    player.stop()
    thread.join(2)
    assert not thread.is_alive()
    assert result == [False]
    assert len(streams[0].blocks) == 1
    assert streams[0].aborted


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

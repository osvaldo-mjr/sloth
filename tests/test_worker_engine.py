"""WorkerEngine against a fake worker process: its start, what a request carries, each kind of answer, and its end."""

import json
import logging
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

import numpy as np
import pytest

from sloth.voice import worker_engine
from sloth.voice.engine import NothingToSay
from sloth.voice.worker_engine import WorkerEngine, WorkerFailed

FAKE = Path(__file__).with_name("fake_voice_worker.py")


class Rig:
    def __init__(self, folder):
        self.record, self.log, self.engines = folder / "record.txt", folder / "worker.log", []

    def engine(self, start="ready", **options):
        engine = WorkerEngine([sys.executable, str(FAKE), str(self.record), start], self.log, **options)
        self.engines.append(engine)
        return engine

    def lines(self):
        return self.record.read_text(encoding="utf-8").splitlines()

    def requests(self):
        return [json.loads(line) for line in self.lines() if line != "start"]

    def starts(self):
        return self.lines().count("start")


@pytest.fixture
def rig(tmp_path):
    rig = Rig(tmp_path)
    yield rig
    for engine in rig.engines:
        engine.unload()


def speak(engine, text="Olá mundo.", language="pt-br", speed=1.3):
    return engine.speak(text, speed, "pf_dora", language)


def test_load_waits_for_the_ready_line_and_a_second_load_does_nothing(rig):
    engine = rig.engine()
    assert not engine.loaded
    engine.load()
    assert engine.loaded
    engine.load()
    assert rig.starts() == 1


def test_what_the_worker_says_on_stderr_is_appended_to_the_log_file(rig):
    rig.log.write_text("before\n", encoding="utf-8")
    engine = rig.engine()
    engine.load()
    engine.unload()
    assert rig.log.read_text(encoding="utf-8").split() == ["before", "the", "worker", "started"]


@pytest.mark.parametrize("start", ["error", "exits", "junk", "other-rate"])
def test_a_worker_that_does_not_start_well_is_stopped_and_said_without_its_message(rig, start):
    engine = rig.engine(start)
    with pytest.raises(WorkerFailed) as caught:
        engine.load()
    assert not engine.loaded and "segredo" not in str(caught.value) and "Loading" not in str(caught.value)


def test_a_worker_that_is_not_ready_in_time_is_stopped(rig):
    engine = rig.engine("slow", ready_timeout=0.3)
    began = time.monotonic()
    with pytest.raises(WorkerFailed):
        engine.load()
    assert time.monotonic() - began < 5 and not engine.loaded


def wait_for(condition, timeout=5.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if condition():
            return True
        time.sleep(0.005)
    return False


def test_giving_up_ends_the_worker_being_started_and_the_load_waiting_for_it_fails_at_once(rig):
    engine, failures = rig.engine("slow"), []

    def load():
        try:
            engine.load()
        except WorkerFailed as error:
            failures.append(error)

    loading = threading.Thread(target=load)
    loading.start()
    assert wait_for(lambda: rig.record.exists() and rig.starts() == 1)
    process = engine._starting
    began = time.monotonic()
    engine.give_up()
    loading.join(10)
    assert time.monotonic() - began < 5 and len(failures) == 1  # the fake would have taken 30 s
    assert process.poll() is not None and not engine.loaded


def test_an_engine_given_up_starts_no_worker_so_a_load_about_to_begin_is_ended_too(rig):
    engine = rig.engine()
    engine.give_up()
    for call in (engine.load, lambda: speak(engine)):
        with pytest.raises(WorkerFailed):
            call()
    assert not rig.record.exists()


def test_giving_up_leaves_a_worker_that_is_ready_to_be_unloaded_as_always(rig):
    engine = rig.engine()
    engine.load()
    process = engine._process
    engine.give_up()
    assert engine.loaded and speak(engine).size
    engine.unload()
    assert process.returncode == 0


def test_a_worker_that_cannot_be_started_at_all_is_a_worker_failure(tmp_path):
    with pytest.raises(WorkerFailed):
        WorkerEngine([str(tmp_path / "nothing.exe")], tmp_path / "worker.log").load()


def test_speak_loads_on_demand_and_returns_the_samples(rig):
    engine = rig.engine()
    samples = speak(engine)
    assert engine.loaded and samples.dtype == np.float32 and samples.shape == (2400,)
    assert np.all(samples == 0.5)
    samples[0] = 0  # the caller owns it
    assert speak(engine, "Oi.").shape == (720,) and rig.starts() == 1  # the next answer starts where this one ended


def test_portuguese_is_sent_in_words_and_english_as_it_was_written(rig):
    engine = rig.engine()
    speak(engine, "São 27,5% de 1250.")
    speak(engine, "It is 1250 now.", "en-us", 1.5)
    speak(engine, "In 2027.", "en-gb")
    assert rig.requests() == [
        {"text": "São vinte e sete vírgula cinco por cento de mil duzentos e cinquenta.", "language": "pt",
         "speed": 1.3},
        {"text": "It is 1250 now.", "language": "en", "speed": 1.5},
        {"text": "In 2027.", "language": "en", "speed": 1.3}]


def test_a_segment_of_more_than_one_line_is_still_one_request(rig):
    speak(rig.engine(), "um\ndois")
    assert [request["text"] for request in rig.requests()] == ["um\ndois"]


@pytest.mark.parametrize("text", ["", "  \n\t"])
def test_a_blank_segment_has_nothing_to_say_and_starts_no_worker(rig, text):
    with pytest.raises(NothingToSay):
        speak(rig.engine(), text)
    assert not rig.record.exists()


def test_a_segment_the_voice_finds_nothing_in_keeps_the_worker(rig):
    engine = rig.engine()
    with pytest.raises(NothingToSay, match="13 characters") as caught:
        speak(engine, "vazio segredo")
    assert "segredo" not in str(caught.value) and engine.loaded
    speak(engine)
    assert rig.starts() == 1


@pytest.mark.parametrize("text", ["falha", "estranho", "lixo", "negativo", "metade", "morre"])
def test_any_other_answer_stops_the_worker_and_the_next_call_starts_another(rig, caplog, text):
    engine = rig.engine()
    with caplog.at_level(logging.DEBUG), pytest.raises(WorkerFailed) as caught:
        speak(engine, f"{text} segredo")
    assert not engine.loaded
    assert "segredo" not in str(caught.value) and "segredo" not in caplog.text
    assert caught.value.__cause__ is None and (caught.value.__context__ is None or caught.value.__suppress_context__)
    assert speak(engine).size and rig.starts() == 2


def test_a_worker_that_never_answers_is_stopped(rig, monkeypatch):
    monkeypatch.setattr(worker_engine, "ANSWER_TIMEOUT", 0.3)
    engine = rig.engine()
    with pytest.raises(WorkerFailed):
        speak(engine, "trava")
    assert not engine.loaded


def test_a_worker_that_died_between_two_calls_is_started_again(rig):
    engine = rig.engine()
    engine.load()
    engine._process.kill()
    engine._process.wait(5)
    assert not engine.loaded
    assert speak(engine).size and rig.starts() == 2


def test_each_answer_is_one_log_line_with_lengths_and_no_text(rig, caplog):
    engine = rig.engine()
    engine.load()
    with caplog.at_level(logging.INFO):
        speak(engine, "São 100 segredos.")
    (line,) = [record.getMessage() for record in caplog.records]
    # 17 characters as they were read; the fake answers 10 ms of sound for each of the 17 sent ("cem" for "100").
    assert re.fullmatch(r"voice worker: 17 characters, \d+\.\d\d s for 0\.17 s of sound", line)


def test_unload_ends_the_worker_and_speaking_again_starts_one(rig):
    engine = rig.engine()
    engine.load()
    process = engine._process
    engine.unload()
    assert process.returncode == 0 and not engine.loaded  # it left by itself once its stdin closed
    engine.unload()
    assert speak(engine).size and rig.starts() == 2


def test_a_worker_that_does_not_leave_is_killed(rig, monkeypatch):
    monkeypatch.setattr(worker_engine, "GOODBYE", 0.2)
    engine = rig.engine("stays")
    engine.load()
    process = engine._process
    engine.unload()
    assert process.poll() not in (None, 0) and not engine.loaded


def test_unload_never_raises(rig, monkeypatch):
    engine = rig.engine()
    engine.load()
    process = engine._process
    monkeypatch.setattr(process, "wait", lambda timeout=None: (_ for _ in ()).throw(
        subprocess.TimeoutExpired("worker", timeout)))
    engine.unload()
    assert not engine.loaded


def test_it_lists_no_voices(rig):
    assert rig.engine().voices("p") == []

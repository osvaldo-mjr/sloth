# SPDX-License-Identifier: GPL-3.0-only
"""The conversation with Sloth, held with fake voices: what is answered, and that no error carries a text out with it."""

import io
import json

import numpy as np
import pytest

from capricore.inference import SpeechGenerationLimit
from errors import NothingToSay
from protocol import run

SECRET = "segredo do banco"
SOUND = np.array([0.0, 0.5, -0.25], dtype=np.float32)
READY = {"ready": True, "sample_rate": 24000}


class FakeVoice:
    """Gives, call by call, what it was made with, raising it when it is an error; and SOUND after that."""

    def __init__(self, *results):
        self.results, self.asked = list(results), []

    def __call__(self, text, language, speed):
        self.asked.append((text, language, speed))
        result = self.results.pop(0) if self.results else SOUND
        if isinstance(result, Exception):
            raise result
        return result


def request(text=SECRET, language="pt", speed=1.3):
    return json.dumps({"text": text, "language": language, "speed": speed}).encode() + b"\n"


def talk(voice, *lines):
    """The exit code and the answers: each one's object, and the bytes of its samples."""
    out = io.BytesIO()
    code = run(lambda: voice, io.BytesIO(b"".join(lines)), out)
    out.seek(0)
    answers = []
    while line := out.readline():
        head = json.loads(line)
        answers.append((head, out.read(4 * head.get("samples", 0))))
    assert answers.pop(0) == (READY, b"")
    return code, answers


def test_says_it_is_ready_and_ends_with_its_input():
    assert talk(FakeVoice()) == (0, [])


def test_answers_a_request_with_little_endian_floats():
    voice = FakeVoice()
    code, answers = talk(voice, request("Olá.", "en", 1.5))
    assert code == 0
    assert voice.asked == [("Olá.", "en", 1.5)]
    [(head, sound)] = answers
    assert head == {"samples": 3}
    assert sound == bytes.fromhex("00000000" "0000003f" "000080be")


def test_samples_of_another_type_still_leave_as_float32():
    _, [(head, sound)] = talk(FakeVoice(SOUND.astype(">f8")), request())
    assert head == {"samples": 3}
    assert sound == SOUND.tobytes()


def test_a_blank_line_is_no_request():
    voice = FakeVoice()
    _, answers = talk(voice, b"\n", b"  \r\n", request())
    assert len(answers) == len(voice.asked) == 1


@pytest.mark.parametrize("text", ["", "  ", "... — !"])
def test_a_text_without_letters_or_digits_never_reaches_the_voice(text):
    voice = FakeVoice()
    _, answers = talk(voice, request(text), request())
    assert answers[0] == ({"error": "nothing to say", "kind": "nothing_to_say"}, b"")
    assert answers[1][0] == {"samples": 3}
    assert len(voice.asked) == 1


def test_a_voice_that_made_no_speech_has_nothing_to_say(capsys):
    _, answers = talk(FakeVoice(NothingToSay()), request())
    assert answers == [({"error": "nothing to say", "kind": "nothing_to_say"}, b"")]
    assert capsys.readouterr() == ("", "")


def test_a_failure_is_told_by_its_type_and_the_next_request_is_answered(capsys):
    _, answers = talk(FakeVoice(KeyError(f"no token for {SECRET}")), request(), request())
    assert answers[0] == ({"error": "KeyError", "kind": "failed"}, b"")
    assert answers[1][0] == {"samples": 3}
    out, err = capsys.readouterr()
    assert out == ""
    assert err.endswith("KeyError\n") and "protocol.py" in err
    assert SECRET not in err and "no token" not in err


@pytest.mark.parametrize("line", [request(language="fr"), request(language="pt-br"), request(speed=0.4),
                                  request(speed=2.1), request(speed=float("nan"))])
def test_a_language_or_a_speed_it_does_not_have_fails(line, capsys):
    voice = FakeVoice()
    _, answers = talk(voice, line)
    assert answers == [({"error": "ValueError", "kind": "failed"}, b"")]
    assert voice.asked == []
    assert SECRET not in capsys.readouterr().err


@pytest.mark.parametrize("speed", [0.5, 2.0])
def test_the_slowest_and_the_fastest_speeds_are_spoken(speed):
    assert talk(FakeVoice(), request(speed=speed))[1][0][0] == {"samples": 3}


@pytest.mark.parametrize("line, kind", [(SECRET.encode() + b"\n", "JSONDecodeError"), (b"\xff\n", "UnicodeDecodeError"),
                                        (b'{"text": "segredo do banco"}\n', "KeyError"), (b"[1]\n", "TypeError")])
def test_a_line_that_is_no_request_fails_and_is_not_quoted(line, kind, capsys):
    code, answers = talk(FakeVoice(), line)
    assert (code, answers) == (0, [({"error": kind, "kind": "failed"}, b"")])
    assert SECRET not in capsys.readouterr().err


def test_speech_that_ran_on_is_asked_for_once_more():
    voice = FakeVoice(SpeechGenerationLimit())
    _, answers = talk(voice, request())
    assert answers[0][0] == {"samples": 3}
    assert voice.asked == [(SECRET, "pt", 1.3)] * 2


def test_speech_that_ran_on_twice_fails():
    voice = FakeVoice(SpeechGenerationLimit(), SpeechGenerationLimit())
    _, answers = talk(voice, request())
    assert answers == [({"error": "SpeechGenerationLimit", "kind": "failed"}, b"")]
    assert len(voice.asked) == 2


def test_a_voice_that_cannot_load_says_so_and_ends(capsys):
    def load():
        raise OSError(f"cannot open {SECRET}")

    out = io.BytesIO()
    assert run(load, io.BytesIO(request()), out) == 1
    assert json.loads(out.getvalue()) == {"error": "the voice could not be loaded"}
    err = capsys.readouterr().err
    assert err.endswith("OSError\n") and SECRET not in err


def test_an_answer_nobody_reads_ends_it_without_quoting_an_earlier_error():
    class Gone(io.BytesIO):
        def write(self, data):
            if b"failed" in data:
                raise BrokenPipeError
            return super().write(data)

    with pytest.raises(BrokenPipeError) as raised:
        run(lambda: FakeVoice(KeyError(SECRET)), io.BytesIO(request()), Gone())
    assert raised.value.__context__ is None

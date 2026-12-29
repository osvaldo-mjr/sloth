"""A stand-in for the voice's worker process, which `test_worker_engine.py` starts: it speaks the same protocol over
stdin and stdout, with silence for a voice and no model.

`fake_voice_worker.py RECORD [START]`: every start and every request is a line appended to the file RECORD; START names
how it starts. How it answers is asked for by a word in the text, so one worker can fail once and its successor not.
Its error messages quote the text on purpose: the tests check that the quotation goes no further."""

import json
import sys
import time

record, start = sys.argv[1], (sys.argv[2:] or ["ready"])[0]
out = sys.stdout.buffer


def note(line: str) -> None:
    with open(record, "a", encoding="utf-8") as file:
        file.write(line.rstrip("\r\n") + "\n")


def say(message: object) -> None:
    out.write(json.dumps(message).encode("utf-8") + b"\n")
    out.flush()


note("start")
print("the worker started", file=sys.stderr, flush=True)
if start == "slow":
    time.sleep(30)
elif start == "error":
    say({"error": "segredo: no card"})
    sys.exit(1)
elif start == "exits":
    sys.exit(1)
elif start == "junk":
    print("Loading model...", flush=True)
say({"ready": True, "sample_rate": 22050 if start == "other-rate" else 24000})

for line in sys.stdin.buffer:
    note(line.decode("utf-8"))
    text = json.loads(line)["text"]
    if "vazio" in text:
        say({"error": f"nothing in {text!r}", "kind": "nothing_to_say"})
    elif "falha" in text:
        say({"error": f"could not say {text!r}", "kind": "failed"})
    elif "estranho" in text:
        say({"error": f"could not say {text!r}", "kind": f"about {text!r}"})
    elif "lixo" in text:
        out.write(f"warning: {text}\n".encode())
        out.flush()
    elif "negativo" in text:
        say({"samples": -1})
    elif "metade" in text:
        say({"samples": 1000})
        out.write(b"\0" * 10)
        out.flush()
        sys.exit(1)
    elif "morre" in text:
        sys.exit(1)
    elif "trava" in text:
        time.sleep(30)
    else:
        count = 240 * len(text)
        say({"samples": count})
        out.write(b"\0\0\0\x3f" * count)  # 0.5, little-endian
        out.flush()
if start == "stays":
    time.sleep(30)  # stdin was closed and it does not leave

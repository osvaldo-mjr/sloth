# SPDX-License-Identifier: GPL-3.0-only
"""The process Sloth starts: `worker.py --weights <folder> --reference <file>`. It loads the voice and then answers
requests over stdin and stdout, as `protocol.py` says, until its stdin closes."""

import sys

from protocol import run
from surroundings import arguments, load_voice, own_stdout


def main() -> int:
    options = arguments("Speaks for Sloth with the Chatterbox voice, over stdin and stdout.")
    return run(lambda: load_voice(options), sys.stdin.buffer, own_stdout())


if __name__ == "__main__":
    sys.exit(main())

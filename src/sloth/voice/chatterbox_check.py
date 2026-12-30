"""The second voice's installer's way to test it without knowing any folder: runs the voice's own `check.py`, in the
voice's own Python, with the folders and the clip its worker is started with.

`python -m sloth.voice.chatterbox_check` lets through what the check prints and exits 0 when the voice worked, 3 when
the card could not be used and 1 for anything else. When a file it needs is missing nothing is started and one line
names it. The file `ready` is written by the voice's check, not here, so this cannot ask whether the voice is installed.
"""

from __future__ import annotations

import subprocess
import sys

from sloth import texts
from sloth.voice import choice

WORKED, OTHER_FAILURE, CARD_FAILURE = 0, 1, 3


def run() -> int:
    missing = choice.missing_pieces("check.py")
    if missing:
        print(texts.CHATTERBOX_PIECE_MISSING.format(name=missing[0].name))
        return OTHER_FAILURE
    try:
        code = subprocess.run(choice.program_command("check.py")).returncode
    except OSError as error:
        print(type(error).__name__)
        return OTHER_FAILURE
    return code if code in (WORKED, CARD_FAILURE) else OTHER_FAILURE


if __name__ == "__main__":
    from sloth.win import console

    console.write_as_the_console_reads()  # the installer shows these lines, read from a pipe
    sys.exit(run())

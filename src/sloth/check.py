"""The installer's voice check: load the voice on the card and make the Portuguese voice say one short sentence, never
played.

`python -m sloth.check` exits 0 and prints nothing when it worked; 3 when the card could not be used; 1 when anything
else failed. On failure it prints one line, `Type: message`. The library's start-up warnings are kept off the console
by the engine itself.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from typing import TextIO

SENTENCE = "Olá, tudo pronto para ler."
WORKED, OTHER_FAILURE, CARD_FAILURE = 0, 1, 3


def _engine():
    from sloth import paths
    from sloth.models import voice_files
    from sloth.voice.engine import KokoroEngine

    return KokoroEngine(*voice_files(paths.models_dir()))


def run(make_engine: Callable[[], object] = _engine, out: TextIO | None = None) -> int:
    """The check itself: the exit code, and on failure its one line written to `out` (stdout by default)."""
    from sloth.config import Settings
    from sloth.voice.engine import is_card_failure

    defaults = Settings()
    try:
        engine = make_engine()
        engine.load()
        samples = engine.speak(SENTENCE, 1.0, defaults.voice, defaults.language)
        if len(samples) == 0:
            raise RuntimeError("the voice gave no sound for the test sentence")
    except Exception as error:
        message = " ".join(str(error).split())
        print(f"{type(error).__name__}: {message}", file=sys.stdout if out is None else out)
        return CARD_FAILURE if is_card_failure(error) else OTHER_FAILURE
    return WORKED


def main() -> int:
    from sloth import logfile, paths
    from sloth.win import console

    # The installer shows the failure's line, read from a pipe; a letter its page lacks must not end the check.
    console.write_as_the_console_reads()
    sys.stdout.reconfigure(errors="replace")
    logfile.set_up(paths.log_file(), None)  # the libraries' log lines go to the file, never to the installer's window
    return run()


if __name__ == "__main__":
    sys.exit(main())

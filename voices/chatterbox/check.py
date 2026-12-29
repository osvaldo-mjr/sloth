# SPDX-License-Identifier: GPL-3.0-only
"""The installer's check: `check.py --weights <folder> --reference <file>` loads the voice and makes it say one
sentence, never played.

It exits 0 when that worked, and leaves the file `ready` in the weights folder, which is how Sloth knows the voice can
be offered; 3 when the video card could not be used (`errors.is_card_failure` says what that is); 1 for anything else.
A failure is one line on stdout, the error's type; where it came from goes to stderr.

`ready` is taken away first, so that it always speaks for the last check and never for libraries since replaced.
"""

import sys
from collections.abc import Callable
from pathlib import Path
from typing import BinaryIO

from errors import NoSound, is_card_failure
from protocol import Speak, report, say
from surroundings import arguments, load_voice, own_stdout

SENTENCE = "Olá, tudo pronto para ler."
WORKED, OTHER_FAILURE, CARD_FAILURE = 0, 1, 3


def check(load: Callable[[], Speak], weights: Path, out: BinaryIO) -> int:
    """Returns the exit code of the process."""
    import numpy as np

    ready = weights / "ready"
    try:
        ready.unlink(missing_ok=True)
        samples = say(load(), SENTENCE, "pt", 1.0)
        if not np.isfinite(samples).all() or not samples.any():  # half precision fails by giving no numbers
            raise NoSound
        ready.write_text("The voice spoke on this computer's video card.\n", encoding="utf-8")
    except Exception as error:
        report(error)
        out.write(type(error).__name__.encode("utf-8") + b"\n")
        out.flush()
        return CARD_FAILURE if is_card_failure(error) else OTHER_FAILURE
    return WORKED


def main() -> int:
    options = arguments("Makes the Chatterbox voice say one sentence, unheard, to see that it works here.")
    return check(lambda: load_voice(options), options.weights, own_stdout())


if __name__ == "__main__":
    sys.exit(main())

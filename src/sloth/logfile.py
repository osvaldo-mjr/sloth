"""Where the program's log goes: a small rotating file in %LOCALAPPDATA%\\Sloth, and the console when there is one.

The log says what went wrong and never what was read. `trace` is for the errors whose message may quote the text (the
voice quotes a segment it cannot pronounce): it keeps the error's type and where it was raised, and drops the message.
"""

from __future__ import annotations

import logging
import logging.handlers
import traceback
from pathlib import Path
from typing import TextIO

MAX_BYTES = 512 * 1024
BACKUPS = 2  # sloth.log.1 and sloth.log.2
_FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s"


def set_up(path: Path, console: TextIO | None, logger: logging.Logger | None = None) -> None:
    """Sends INFO and above to `path`, rotated at MAX_BYTES with BACKUPS older copies, and to `console` unless it is
    None (under pythonw there is no console). A file that cannot be opened is said on the console and left out."""
    logger = logger or logging.getLogger()
    logger.setLevel(logging.INFO)
    formatter = logging.Formatter(_FORMAT)
    handlers: list[logging.Handler] = []
    if console is not None:
        handlers.append(logging.StreamHandler(console))
    failure: OSError | None = None
    try:
        handlers.append(logging.handlers.RotatingFileHandler(path, maxBytes=MAX_BYTES, backupCount=BACKUPS,
                                                             encoding="utf-8"))
    except OSError as error:
        failure = error
    for handler in handlers:
        handler.setLevel(logging.INFO)  # DEBUG lines of the libraries carry what is read; they never get in
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    if failure is not None:
        logger.warning("the log file %s could not be opened: %s", path, failure)


def trace(error: BaseException) -> str:
    """Where `error` was raised, frame by frame, and its type, without its message."""
    frames = "".join(traceback.format_tb(error.__traceback__))
    kind = type(error)
    return f"Traceback (most recent call last):\n{frames}{kind.__module__}.{kind.__qualname__}"

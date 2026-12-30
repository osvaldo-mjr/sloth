"""What a program prints for the installer's window, in the letters that window reads.

The installers run `python -m sloth.models` and the voice checks through a pipe and show the lines themselves.
Python writes to a pipe in the Windows code page (1252 on a Portuguese or English Windows) and PowerShell reads a pipe
in the console's (850 or 437 there), so "já estão" was shown as "jß estÒo". A stream that is the console itself is not
touched: Python writes to it in Unicode.
"""

from __future__ import annotations

import ctypes
import io
import sys
from collections.abc import Callable, Iterable
from typing import TextIO


def _console_page() -> int:
    """The code page the console shows output in; 0 when the process has no console."""
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.GetConsoleOutputCP.argtypes = []
    kernel32.GetConsoleOutputCP.restype = ctypes.c_uint
    return kernel32.GetConsoleOutputCP()


def write_as_the_console_reads(streams: Iterable[TextIO | None] | None = None,
                               page: Callable[[], int] = _console_page) -> None:
    """Has each piped stream, stdout and stderr when none is given, write in the console's code page. A letter that
    page lacks is written as a question mark: a message must not end the program that prints it."""
    number = page()
    if not number:
        return
    for stream in (sys.stdout, sys.stderr) if streams is None else streams:
        if stream is None or stream.isatty():
            continue
        try:
            stream.reconfigure(encoding=f"cp{number}", errors="replace")
        except (LookupError, ValueError, AttributeError, io.UnsupportedOperation):
            pass  # a page Python does not know, or a stream that is not text: left as it was

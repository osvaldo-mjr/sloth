"""Microsoft's C++ runtime, loaded from the program's own environment before any library that needs it.

The voice's library (onnxruntime) and the phonemizer's (espeak-ng) are built with Microsoft's compiler and need its
runtime, `msvcp140.dll` and `msvcp140_1.dll`. A new Windows has no `msvcp140_1.dll` at all, and its `msvcp140.dll` is
the one of 2015, older than those libraries were built for. Most computers are given a current one by some other
program, which is why this was first seen on 2026-12-31, on the owner's freshly installed Windows: the install stopped
at the voice test with "DLL load failed while importing onnxruntime_pybind11_state".

The package `msvc-runtime` puts Microsoft's own signed files in the environment's folder. Windows does not look there
by itself, because the program that runs is the Python the environment points to, which lives in another folder. So
they are loaded here by their full path, and a library that later asks for one by name is given the one already
loaded. That is also why this runs when the package is first imported: the copy loaded first is the one that serves.

Nothing here can stop the program: without the files, or with one Windows refuses, the copy Windows has, if any,
serves as it did before.
"""

from __future__ import annotations

import ctypes
import sys
from collections.abc import Callable
from pathlib import Path

LIBRARIES = ("msvcp140.dll", "msvcp140_1.dll")  # in this order: the second needs the first


def load(folder: Path | None = None, open_library: Callable[[str], object] | None = None) -> list[str]:
    """Loads each library found in `folder`, the environment's when none is given; the names of those loaded."""
    folder = Path(sys.prefix) if folder is None else Path(folder)
    open_library = ctypes.WinDLL if open_library is None else open_library
    loaded = []
    for name in LIBRARIES:
        path = folder / name
        if not path.is_file():
            continue
        try:
            open_library(str(path))
        except OSError:
            continue
        loaded.append(name)
    return loaded

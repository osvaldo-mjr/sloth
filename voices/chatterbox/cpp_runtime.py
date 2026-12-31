# SPDX-License-Identifier: GPL-3.0-only
"""Microsoft's C++ runtime, loaded from this environment before any library that needs it.

PyTorch's libraries are built with Microsoft's compiler and need its runtime. A new Windows has no `vcomp140.dll`,
which torchaudio asks for, and its `msvcp140.dll` is the one of 2015, older than these libraries were built for. Most
computers are given current ones by some other program, which is why this was first seen on 2026-12-31, on a freshly
installed Windows: torchaudio could not be imported there ("Could not find module ... libtorchaudio.pyd (or one of
its dependencies)").

The package `msvc-runtime` puts Microsoft's own signed files in the environment's folder. Windows does not look there
by itself, because the program that runs is the Python the environment points to, which lives in another folder. So
they are loaded here by their full path, and a library that later asks for one by name is given the one already
loaded. The copy loaded first is the one that serves, so this comes before the voice's libraries are imported.

Nothing here can stop the program: without the files, or with one Windows refuses, the copy Windows has, if any,
serves as it did before.

Sloth's own environment does the same in `src/sloth/win/cpp_runtime.py`; this folder is a program apart and shares
no code with it.
"""

import ctypes
import sys
from collections.abc import Callable
from pathlib import Path

LIBRARIES = ("msvcp140.dll", "vcomp140.dll")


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

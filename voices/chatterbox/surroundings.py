# SPDX-License-Identifier: GPL-3.0-only
"""What both programs of this folder settle before any library is imported: their two arguments, a stdout that only
they write to, libraries that ask nothing of the network and keep their files in the weights folder, and Microsoft's
C++ runtime loaded from the environment."""

import argparse
import os
import sys
import warnings
from pathlib import Path
from typing import BinaryIO

import cpp_runtime


def arguments(description: str, argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--weights", type=Path, required=True, help="the folder with the model's files")
    parser.add_argument("--reference", type=Path, required=True, help="a recording of the voice to speak with")
    return parser.parse_args(argv)


def own_stdout() -> BinaryIO:
    """The real stdout. Whatever else writes to stdout from here on, in Python or in a library's C code, lands in
    stderr."""
    sys.stdout.flush()
    real = os.fdopen(os.dup(1), "wb")
    os.dup2(2, 1)
    sys.stdout = sys.stderr
    return real


def keep_inside(weights: Path) -> None:
    """Has to come before the first import of a library: each reads these once."""
    kernels = weights / "cuda-cache"
    kernels.mkdir(exist_ok=True)
    os.environ["CUDA_CACHE_PATH"] = str(kernels)  # else the driver keeps what it compiles in %APPDATA%\NVIDIA
    os.environ["HF_HOME"] = str(weights / ".hf")
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    os.environ["TQDM_DISABLE"] = "1"  # a progress bar a sentence would fill the log


def load_voice(options: argparse.Namespace):
    """The voice's `speak`. The libraries are imported here and not before."""
    keep_inside(options.weights)
    cpp_runtime.load()  # a new Windows lacks what PyTorch's libraries are built against
    # Two libraries announce, at every load, changes planned for versions this program is locked away from. In the
    # installer's window those lines read like a failure, and they are not one.
    warnings.filterwarnings("ignore", category=FutureWarning)
    from synthesis import load

    return load(options.weights, options.reference)

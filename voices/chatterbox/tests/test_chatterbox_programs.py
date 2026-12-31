# SPDX-License-Identifier: GPL-3.0-only
"""`worker.py` and `check.py` as real processes, with a stand-in for `synthesis.py`: what reaches their stdout when a
library prints there too, and where the libraries are told to keep their files."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

FOLDER = Path(__file__).resolve().parents[1]

# Runs one of the programs with a voice that prints, from Python and past it, and that needs no library.
STAND_IN = """
import ctypes, os, runpy, sys, types
import numpy

def home_of(library):
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.GetModuleHandleW.argtypes = [ctypes.c_wchar_p]
    kernel32.GetModuleHandleW.restype = ctypes.c_void_p
    kernel32.GetModuleFileNameW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_uint]
    handle = kernel32.GetModuleHandleW(library)
    if not handle:
        return "not loaded"
    path = ctypes.create_unicode_buffer(1024)
    kernel32.GetModuleFileNameW(handle, path, 1024)
    return os.path.dirname(path.value)

def load(weights, reference):
    kept = {name: os.environ[name] for name in ("HF_HOME", "HF_HUB_OFFLINE", "CUDA_CACHE_PATH")}
    print("loading", reference.name, kept, flush=True)
    print("runtime", {library: home_of(library) for library in ("msvcp140.dll", "vcomp140.dll")}, flush=True)
    os.write(1, b"from C\\n")
    def speak(text, language, speed):
        print("speaking")
        return numpy.frombuffer(b"\\n\\r\\n\\n" * 5000, dtype="<f4")
    return speak

sys.modules["synthesis"] = types.SimpleNamespace(load=load)
program = sys.argv.pop(1)
sys.path.insert(0, os.path.dirname(program))
sys.argv[0] = program
runpy.run_path(program, run_name="__main__")
"""


def start(program, weights, given=b""):
    # `synthesis` must be the stand-in's word on where files go, not this machine's.
    inherited = {name: value for name, value in os.environ.items() if not name.startswith(("HF_", "CUDA_"))}
    return subprocess.run([sys.executable, "-c", STAND_IN, str(FOLDER / program), "--weights", str(weights),
                           "--reference", "clip.flac"], input=given, capture_output=True, timeout=60, env=inherited)


def test_only_answers_reach_the_workers_stdout(tmp_path):
    ended = start("worker.py", tmp_path, json.dumps({"text": "Olá", "language": "pt", "speed": 1}).encode() + b"\n")
    assert ended.returncode == 0, ended.stderr
    ready, head, sound = ended.stdout.split(b"\n", 2)
    assert json.loads(ready) == {"ready": True, "sample_rate": 24000}
    assert json.loads(head) == {"samples": 5000}
    assert sound == b"\n\r\n\n" * 5000
    for printed in (b"loading clip.flac", b"from C", b"speaking"):
        assert printed in ended.stderr


def test_the_libraries_are_kept_inside_the_weights_folder(tmp_path):
    ended = start("worker.py", tmp_path)
    kept = {"HF_HOME": str(tmp_path / ".hf"), "HF_HUB_OFFLINE": "1", "CUDA_CACHE_PATH": str(tmp_path / "cuda-cache")}
    assert repr(kept).encode() in ended.stderr


@pytest.mark.parametrize("program", ["worker.py", "check.py"])
def test_microsofts_runtime_is_the_environments_own_by_the_time_the_voice_is_imported(program, tmp_path):
    """A new Windows has no `vcomp140.dll` and only the `msvcp140.dll` of 2015: the libraries must find these loaded."""
    ended = start(program, tmp_path)
    assert ended.returncode == 0, ended.stderr
    ours = {"msvcp140.dll": sys.prefix, "vcomp140.dll": sys.prefix}
    assert f"runtime {ours!r}".encode() in ended.stderr, ended.stderr


def test_a_worker_whose_weights_are_missing_says_so(tmp_path):
    ended = start("worker.py", tmp_path / "none")
    assert ended.returncode == 1
    assert json.loads(ended.stdout) == {"error": "the voice could not be loaded"}


def test_the_check_exits_0_and_says_nothing_on_stdout(tmp_path):
    ended = start("check.py", tmp_path)
    assert (ended.returncode, ended.stdout) == (0, b""), ended.stderr
    assert (tmp_path / "ready").is_file()


def test_the_check_says_the_type_of_a_failure(tmp_path):
    ended = start("check.py", tmp_path / "none")
    assert (ended.returncode, ended.stdout) == (1, b"FileNotFoundError\n")

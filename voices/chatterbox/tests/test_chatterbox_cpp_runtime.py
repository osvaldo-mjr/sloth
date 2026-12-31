# SPDX-License-Identifier: GPL-3.0-only
"""Microsoft's C++ runtime comes with the voice's environment and is loaded by full path: a new Windows lacks the
library torchaudio needs, and the voice could not be imported there on 2026-12-31."""

import sys
from pathlib import Path

import pytest

import cpp_runtime


def folder_with(tmp_path, *names):
    for name in names:
        (tmp_path / name).write_bytes(b"")
    return tmp_path


def test_the_libraries_are_loaded_by_full_path_in_their_order(tmp_path):
    opened = []
    folder = folder_with(tmp_path, *reversed(cpp_runtime.LIBRARIES))
    assert cpp_runtime.load(folder, opened.append) == list(cpp_runtime.LIBRARIES)
    assert opened == [str(folder / name) for name in cpp_runtime.LIBRARIES]


def test_the_library_torchaudio_needs_is_among_them():
    assert "vcomp140.dll" in cpp_runtime.LIBRARIES


def test_a_library_that_is_not_in_the_folder_is_skipped(tmp_path):
    opened = []
    assert cpp_runtime.load(folder_with(tmp_path, "vcomp140.dll"), opened.append) == ["vcomp140.dll"]
    assert cpp_runtime.load(tmp_path / "nowhere", opened.append) == []
    assert len(opened) == 1


def test_a_library_windows_refuses_does_not_stop_the_others_or_the_program(tmp_path):
    def refuse_the_first(path):
        if path.endswith(cpp_runtime.LIBRARIES[0]):
            raise OSError("not a valid Win32 application")

    folder = folder_with(tmp_path, *cpp_runtime.LIBRARIES)
    assert cpp_runtime.load(folder, refuse_the_first) == list(cpp_runtime.LIBRARIES[1:])


def test_the_folder_is_the_environment_when_none_is_given(monkeypatch, tmp_path):
    opened = []
    monkeypatch.setattr(sys, "prefix", str(folder_with(tmp_path, "vcomp140.dll")))
    assert cpp_runtime.load(open_library=opened.append) == ["vcomp140.dll"]
    assert opened == [str(tmp_path / "vcomp140.dll")]


@pytest.mark.parametrize("name", ["pyproject.toml", "uv.lock"])
def test_the_voices_environment_asks_for_the_package_that_brings_them(name):
    """These tests run in Sloth's environment, so the voice's own lists of libraries are read."""
    assert "msvc-runtime" in (Path(__file__).resolve().parents[1] / name).read_text(encoding="utf-8")

"""Microsoft's C++ runtime comes with the program and is loaded before any library that needs it: a new Windows does
not have it, and the install stopped there on 2026-12-31."""

import ctypes
import sys
from pathlib import Path

import pytest

import sloth  # noqa: F401  (importing the package is what loads the runtime)
from sloth.win import cpp_runtime


def folder_with(tmp_path, *names):
    for name in names:
        (tmp_path / name).write_bytes(b"")
    return tmp_path


def test_both_libraries_are_loaded_by_full_path_and_the_one_the_other_needs_first(tmp_path):
    opened = []
    folder = folder_with(tmp_path, "msvcp140_1.dll", "msvcp140.dll")
    assert cpp_runtime.load(folder, opened.append) == ["msvcp140.dll", "msvcp140_1.dll"]
    assert opened == [str(folder / "msvcp140.dll"), str(folder / "msvcp140_1.dll")]


def test_a_library_that_is_not_in_the_folder_is_skipped(tmp_path):
    opened = []
    assert cpp_runtime.load(folder_with(tmp_path, "msvcp140.dll"), opened.append) == ["msvcp140.dll"]
    assert cpp_runtime.load(tmp_path / "nowhere", opened.append) == []
    assert len(opened) == 1


def test_a_library_windows_refuses_does_not_stop_the_other_or_the_program(tmp_path):
    def refuse_the_first(path):
        if path.endswith("msvcp140.dll"):
            raise OSError("not a valid Win32 application")

    folder = folder_with(tmp_path, "msvcp140.dll", "msvcp140_1.dll")
    assert cpp_runtime.load(folder, refuse_the_first) == ["msvcp140_1.dll"]


def test_the_folder_is_the_environment_when_none_is_given(monkeypatch, tmp_path):
    opened = []
    monkeypatch.setattr(sys, "prefix", str(folder_with(tmp_path, "msvcp140.dll")))
    assert cpp_runtime.load(open_library=opened.append) == ["msvcp140.dll"]
    assert opened == [str(tmp_path / "msvcp140.dll")]


@pytest.mark.parametrize("name", cpp_runtime.LIBRARIES)
def test_the_environment_carries_the_library(name):
    """What keeps the package that brings them among the dependencies."""
    assert (Path(sys.prefix) / name).is_file()


@pytest.mark.parametrize("name", cpp_runtime.LIBRARIES)
def test_importing_the_program_has_loaded_the_environments_own_copy(name):
    """Whatever asks for the library by name from here on is given the first one loaded: it has to be this one, and
    not the copy of 2015 a new Windows keeps in System32."""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.GetModuleHandleW.argtypes = [ctypes.c_wchar_p]
    kernel32.GetModuleHandleW.restype = ctypes.c_void_p
    kernel32.GetModuleFileNameW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_uint]
    handle = kernel32.GetModuleHandleW(name)
    assert handle, f"{name} is not loaded"
    path = ctypes.create_unicode_buffer(1024)
    kernel32.GetModuleFileNameW(handle, path, 1024)
    assert Path(path.value).parent == Path(sys.prefix)

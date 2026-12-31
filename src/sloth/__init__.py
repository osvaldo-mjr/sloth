"""Sloth reads the selected text aloud with a neural voice on the video card: Portuguese in a Portuguese voice, and a
passage written in English in an English one."""

from sloth.win import cpp_runtime

# Before anything else of the program is imported: the first copy of Microsoft's C++ runtime a process loads is the
# one every library is given, and a new Windows has only an old one (see `win/cpp_runtime.py`).
cpp_runtime.load()

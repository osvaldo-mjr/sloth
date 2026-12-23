"""The one thread Tk lives on, for every Sloth window, and the way the rest of the program reaches it.

pystray owns the main thread, so Tk lives on a thread of its own for the life of the process, started the first time
any window is asked for: one Tk root that is never shown, and each window a toplevel of it, so opening one leaves the
other as it is. Every Tk call happens on that thread; the tray and the shortcuts reach it through a queue the thread
polls, each request naming the window and what to open it on. A window is built the first time it is asked for. One
that cannot be built is logged once, and its tray item then does what it did before the window existed (opens a file
in the editor), each time; when Tk itself cannot be had, every window does. Quitting Sloth ends the thread.

The thread is made aware of the display's scale before Tk is made (`sloth.win.dpi`), so every window on it is sharp,
and the scale is measured once, on the hidden root, and handed to each window as it is built.
"""

from __future__ import annotations

import gc
import logging
import queue
import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

_log = logging.getLogger(__name__)
_POLL_MS = 100
_SHOW, _QUIT = "show", "quit"

# What builds a window: given its toplevel (still hidden) and the display's scale, the drawing, whose
# `present(argument)` shows it in front.
Build = Callable[[object, float], object]


@dataclass
class _Window:
    build: Build
    fallback: Callable[[], None]
    asked: bool = False  # a show has been queued for it: the first waits for the build, the others do not
    built: bool = False
    settled: threading.Event = field(default_factory=threading.Event)  # built, or known it cannot be


def serve_windows(builders: Mapping[str, Build], requests: queue.Queue,
                  settle: Callable[[str, bool], None]) -> None:
    """The thread's whole life: made aware of the display's scale, Tk made, then requests served until a quit, each
    window built at its first show and `settle`d with whether it could be. Without Tk it is logged and returns,
    settling nothing."""
    root = None
    try:
        from sloth.win import dpi

        dpi.make_thread_aware()
        import tkinter as tk

        root = tk.Tk()
        root.withdraw()
        root.report_callback_exception = lambda kind, error, trace: _log.error(
            "a window failed", exc_info=(kind, error, trace))
        scale = dpi.window_scale(frame_of(root))
    except Exception:
        _log.exception("the windows could not be made; the tray opens files instead")
        _destroy(root)
        root = None
        gc.collect()
        return
    drawn: dict[str, object] = {}
    refused: set[str] = set()

    def build(name: str) -> object | None:
        toplevel = None
        try:
            toplevel = tk.Toplevel(root)
            toplevel.withdraw()
            window = builders[name](toplevel, scale)
        except Exception:
            _log.exception("the %s window could not be made; the tray opens its file instead", name)
            _destroy(toplevel)
            refused.add(name)
            settle(name, False)
            return None
        drawn[name] = window
        settle(name, True)
        return window

    def present(name: str, argument) -> None:
        window = drawn.get(name)
        if window is None and name not in refused:
            window = build(name)
        if window is None:
            return
        try:
            window.present(argument)
        except Exception:
            _log.exception("the %s window could not be shown", name)

    def poll() -> None:
        while True:
            try:
                kind, name, argument = requests.get_nowait()
            except queue.Empty:
                break
            if kind == _QUIT:
                root.quit()
                return
            present(name, argument)
        root.after(_POLL_MS, poll)

    poll()
    try:
        root.mainloop()
    finally:
        _destroy(root)
        root = None
        drawn.clear()
        gc.collect()  # every Tk object is freed here, on its own thread: Tcl aborts when another thread frees one


def _destroy(widget) -> None:
    if widget is not None:
        try:
            widget.destroy()
        except Exception:
            _log.warning("a window could not be destroyed", exc_info=True)


def frame_of(widget) -> int:
    """The toplevel's frame: the window Windows knows, which holds the one Tk draws in."""
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32")
    user32.GetParent.argtypes = [wintypes.HWND]
    user32.GetParent.restype = wintypes.HWND
    return user32.GetParent(widget.winfo_id()) or widget.winfo_id()


class WindowThread:
    """What the tray and the shortcuts hold: `add` each window before the first show, then `show` and `stop` from any
    thread. The thread starts at the first show of any window; a window's first show waits for it to be built, and
    does the window's `fallback` instead when it could not be."""

    def __init__(
        self,
        serve: Callable[[Mapping[str, Build], queue.Queue, Callable[[str, bool], None]], None] = serve_windows,
        wait_seconds: float = 10.0,
    ) -> None:
        self._serve = serve
        self._wait = wait_seconds
        self._windows: dict[str, _Window] = {}
        self._requests: queue.Queue = queue.Queue()
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._over = threading.Event()  # the thread has ended, whatever it built

    def add(self, name: str, build: Build, fallback: Callable[[], None]) -> Callable[..., None]:
        """A window the thread can show: `build` draws it, `fallback` is what its tray item does when it cannot be
        drawn. Returns its `show`."""
        self._windows[name] = _Window(build, fallback)
        return lambda argument=None: self.show(name, argument)

    def show(self, name: str, argument=None) -> None:
        """The window `name` in front, opened on `argument` (a word, for the pronunciations), or as it was when there
        is none."""
        window = self._windows[name]
        with self._lock:
            if self._over.is_set() or window.settled.is_set() and not window.built:
                pass  # no window, now or ever: its old action instead
            else:
                if self._thread is None:
                    self._thread = threading.Thread(target=self._run, name="sloth-windows", daemon=True)
                    self._thread.start()
                self._requests.put((_SHOW, name, argument))  # served once Tk, and the window, are built
                if window.asked:
                    return
                window.asked = True
        window.settled.wait(self._wait)
        if not window.built:
            window.fallback()

    def stop(self) -> None:
        with self._lock:
            thread = self._thread
        if thread is None:
            return
        self._requests.put((_QUIT, None, None))
        thread.join(timeout=2.0)

    def _settle(self, name: str, built: bool) -> None:
        window = self._windows[name]
        window.built = built
        window.settled.set()

    def _run(self) -> None:
        try:
            self._serve({name: window.build for name, window in self._windows.items()}, self._requests, self._settle)
        except Exception:
            _log.exception("the window thread stopped")
        finally:
            self._over.set()
            for window in self._windows.values():
                window.settled.set()  # a show waiting for a build that will never come waits no longer

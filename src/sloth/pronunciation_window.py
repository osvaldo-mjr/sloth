"""The pronunciations window: tkinter as the thin shell over `pronunciation_screen`, on a thread of its own.

pystray owns the main thread, so Tk lives on one thread for the life of the process, started the first time the
window is asked for. Every Tk call happens on that thread; the tray reaches it through a queue the thread polls.
Closing the window hides it, asking again shows it with its list read afresh from disk, and quitting Sloth ends the
thread. A window that cannot be made (no tkinter, no Tk) is logged once, and the tray then opens the file in the editor.

`PronunciationWindow` is the thread and the queue; `Window` is the drawing, built on a root it is given, so it can be
built away from the tray too. What it shows and does is all `Screen`'s: this file only draws a `View` and hands the
fields' text back.
"""

from __future__ import annotations

import base64
import gc
import io
import logging
import queue
import threading
from collections.abc import Callable

from sloth import texts
from sloth.pronunciation_screen import Screen, View

_log = logging.getLogger(__name__)
_POLL_MS = 100
_SHOW, _QUIT = "show", "quit"

# Pixel measures at 100%; each is multiplied by the display's scale.
_SIZE = (560, 460)
_MIN_SIZE = (460, 340)  # and never narrower than the row of buttons
_PAD = 12
_GAP = 6
_COLUMNS = (("word", 170), ("spelling", 200), ("source", 120))  # the last keeps its width; the two others share the rest
_ROW_PAD = 8  # added to the font's line height to make a row of the list
# Inside a button, a heading of the list and a field, sideways and up and down: the theme's own are fixed pixels, which
# a scaled display would leave cramped around a scaled font.
_BUTTON_PAD = (10, 3)
_HEADING_PAD = (0, 3)
_ENTRY_PAD = (4, 2)


class Window:
    """The widgets on `root` and what they do; `present` shows it, `hide` hides it. Tk calls only, on root's thread."""

    def __init__(self, root, screen: Screen, scale: float) -> None:
        import tkinter as tk
        from tkinter import font as tkfont
        from tkinter import ttk

        self._root, self._screen, self._scale = root, screen, scale
        self._placed = False
        self._rendering = False
        self._view: View | None = None
        px = self._px

        root.title(texts.PRON_TITLE)
        root.protocol("WM_DELETE_WINDOW", self.hide)
        self._icons = _icons(root, scale)
        root.iconphoto(True, *self._icons)

        style = ttk.Style(root)
        if "vista" in style.theme_names():
            style.theme_use("vista")
        line = tkfont.nametofont("TkDefaultFont").metrics("linespace")
        style.configure("Treeview", rowheight=line + px(_ROW_PAD))
        for name, (sideways, upright) in (("TButton", _BUTTON_PAD), ("Treeview.Heading", _HEADING_PAD),
                                          ("TEntry", _ENTRY_PAD)):
            style.configure(name, padding=(px(sideways), px(upright)))

        outer = ttk.Frame(root, padding=px(_PAD))
        outer.grid(row=0, column=0, sticky="nsew")
        root.columnconfigure(0, weight=1)
        root.rowconfigure(0, weight=1)
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(1, weight=1)

        hint = ttk.Label(outer, text=texts.PRON_HINT, justify="left")
        hint.grid(row=0, column=0, sticky="ew", pady=(0, px(_GAP)))
        hint.bind("<Configure>", lambda event: hint.configure(wraplength=max(event.width, 1)))

        listing = ttk.Frame(outer)
        listing.grid(row=1, column=0, sticky="nsew")
        listing.columnconfigure(0, weight=1)
        listing.rowconfigure(0, weight=1)
        self._tree = ttk.Treeview(listing, columns=[name for name, _ in _COLUMNS], show="headings",
                                  selectmode="browse")
        for (name, width), heading in zip(_COLUMNS, (texts.PRON_WORD, texts.PRON_SPELLING, "")):
            self._tree.heading(name, text=heading, anchor="w")
            self._tree.column(name, width=px(width), minwidth=0, stretch=False, anchor="w")
        self._tree.bind("<Configure>", self._fit_columns, add=True)
        scroll = ttk.Scrollbar(listing, orient="vertical", command=self._tree.yview)
        self._tree.configure(yscrollcommand=scroll.set)
        self._tree.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")
        self._tree.bind("<<TreeviewSelect>>", self._chosen)

        fields = ttk.Frame(outer)
        fields.grid(row=2, column=0, sticky="ew", pady=(px(_PAD), 0))
        fields.columnconfigure(0, weight=1, uniform="field")
        fields.columnconfigure(1, weight=1, uniform="field")
        self._word = tk.StringVar(root)
        self._spelling = tk.StringVar(root)
        for column, (label, variable) in enumerate(((texts.PRON_WORD, self._word),
                                                    (texts.PRON_SPELLING, self._spelling))):
            right = px(_GAP) if column == 0 else 0
            ttk.Label(fields, text=label).grid(row=0, column=column, sticky="w", padx=(0, right))
            entry = ttk.Entry(fields, textvariable=variable)
            entry.grid(row=1, column=column, sticky="ew", padx=(0, right), pady=(px(2), 0))
            if column == 0:
                self._word_entry = entry
        self._word.trace_add("write", self._typed)
        self._spelling.trace_add("write", self._typed)

        self._buttons = buttons = ttk.Frame(outer)
        buttons.grid(row=3, column=0, sticky="ew", pady=(px(_GAP), 0))
        ttk.Button(buttons, text=texts.PRON_HEAR_TODAY, command=lambda: self._act(self._screen.hear_today)
                   ).pack(side="left")
        ttk.Button(buttons, text=texts.PRON_HEAR_THIS_WAY, command=lambda: self._act(self._screen.hear_this_way)
                   ).pack(side="left", padx=(px(_GAP), 0))
        ttk.Button(buttons, text=texts.PRON_SAVE, default="active", command=self._save).pack(side="right")
        self._remove = ttk.Button(buttons, text=texts.PRON_REMOVE, command=lambda: self._act(self._screen.remove))
        self._remove.pack(side="right", padx=(0, px(_GAP)))

        self._status = ttk.Label(outer, text="", justify="left")
        self._status.grid(row=4, column=0, sticky="ew", pady=(px(_GAP), 0))
        self._status.bind("<Configure>", lambda event: self._status.configure(wraplength=max(event.width, 1)))

        root.bind("<Return>", self._save)
        root.bind("<KP_Enter>", self._save)
        root.bind("<Escape>", lambda event: self.hide())

    # --- shown and hidden ---

    def prepare(self) -> None:
        """Reads the list afresh and, the first time, sizes the window and centres it on the primary screen's work
        area. Draws nothing on the screen."""
        self._render(self._screen.open(self._word.get(), self._spelling.get()))
        if not self._placed:
            self._place()
            self._placed = True

    def present(self) -> None:
        """Shows the window in front, with the list read afresh and the keyboard in the left field."""
        self.prepare()
        root = self._root
        root.deiconify()
        root.lift()
        root.attributes("-topmost", True)  # past the rule that keeps a background thread from taking the front
        root.after_idle(root.attributes, "-topmost", False)
        root.focus_force()
        self._word_entry.focus_set()
        root.update_idletasks()
        if self._view is not None and self._view.selected is not None:
            self._tree.see(str(self._view.selected))

    def hide(self) -> None:
        self._root.withdraw()

    def _place(self) -> None:
        """Its least size, then its first size and place: centred on the primary screen's work area."""
        from sloth.win import dpi

        root = self._root
        root.update_idletasks()
        root.minsize(max(self._buttons.winfo_reqwidth() + 2 * self._px(_PAD), self._px(_MIN_SIZE[0])),
                     self._px(_MIN_SIZE[1]))
        width = max(root.winfo_reqwidth(), self._px(_SIZE[0]))
        height = max(root.winfo_reqheight(), self._px(_SIZE[1]))
        try:
            left, top, right, bottom = dpi.work_area()
        except OSError:
            left, top, right, bottom = 0, 0, root.winfo_screenwidth(), root.winfo_screenheight()
        x = left + max((right - left - width) // 2, 0)
        y = top + max((bottom - top - height) // 2, 0)
        root.geometry(f"{width}x{height}+{x}+{y}")

    # --- what the widgets do ---

    def _px(self, measure: float) -> int:
        return round(measure * self._scale)

    def _fit_columns(self, event) -> None:
        """The columns across the list's whole width at any size: Tk's own stretching leaves the last one cut when the
        window is made narrow."""
        (word, word_width), (spelling, spelling_width), (source, source_width) = _COLUMNS
        inside = max(event.width - self._px(4), 0)  # less the list's border
        kept = min(self._px(source_width), inside // 3)
        shared = inside - kept
        first = shared * word_width // (word_width + spelling_width)
        for name, width in ((word, first), (spelling, shared - first), (source, kept)):
            self._tree.column(name, width=width)

    def _fields(self) -> tuple[str, str]:
        return self._word.get(), self._spelling.get()

    def _act(self, action: Callable[[str, str], View]) -> None:
        self._render(action(*self._fields()))

    def _save(self, event=None) -> str:
        self._act(self._screen.save)
        return "break"

    def _typed(self, *ignored) -> None:
        if not self._rendering:
            self._render(self._screen.typed(*self._fields()))

    def _chosen(self, event=None) -> None:
        if self._rendering or self._view is None:
            return
        chosen = self._tree.selection()
        if not chosen:
            return
        index = int(chosen[0])
        if index != self._view.selected:  # a row the person chose, not the one the view already selects
            self._render(self._screen.choose(index))

    def _render(self, view: View) -> None:
        self._rendering = True
        try:
            tree = self._tree
            if self._view is None or view.rows != self._view.rows:
                tree.delete(*tree.get_children())
                for index, row in enumerate(view.rows):
                    tree.insert("", "end", iid=str(index), values=(row.written, row.spoken, row.source))
            wanted = () if view.selected is None else (str(view.selected),)
            if tuple(tree.selection()) != wanted:
                tree.selection_set(wanted)
                if wanted and tree.winfo_ismapped():  # unmapped, the list has no height and would scroll it to the top
                    tree.see(wanted[0])
            if self._word.get() != view.word:
                self._word.set(view.word)
            if self._spelling.get() != view.spelling:
                self._spelling.set(view.spelling)
            self._remove.state(["!disabled"] if view.removable else ["disabled"])
            self._status.configure(text=view.status)
            self._view = view
        finally:
            self._rendering = False


def _icons(root, scale: float) -> list:
    """The tray's icon at the window's two sizes, small and large."""
    import tkinter as tk

    from sloth.tray import draw_icon

    images = []
    for size in (16, 32):
        buffer = io.BytesIO()
        draw_icon(max(round(size * scale), 16)).save(buffer, format="PNG")
        images.append(tk.PhotoImage(master=root, data=base64.b64encode(buffer.getvalue()).decode("ascii"),
                                    format="png"))
    return images


def serve_window(make_screen: Callable[[], Screen], requests: queue.Queue, ready: Callable[[], None]) -> None:
    """The window thread's whole life: made aware of the display's scale, Tk and the window built, the window shown,
    then requests served until a quit. A window that cannot be built is logged and returns without `ready`."""
    root = window = None
    try:
        from sloth.win import dpi

        dpi.make_thread_aware()
        import tkinter as tk

        root = tk.Tk()
        root.withdraw()
        root.report_callback_exception = lambda kind, error, trace: _log.error(
            "the pronunciations window failed", exc_info=(kind, error, trace))
        window = Window(root, make_screen(), dpi.window_scale(_frame(root)))
    except Exception:
        _log.exception("the pronunciations window could not be made; the tray opens the file instead")
        _destroy(root)
        root = window = None
        gc.collect()
        return
    ready()

    def present() -> None:
        try:
            window.present()
        except Exception:
            _log.exception("the pronunciations window could not be shown")

    def poll() -> None:
        while True:
            try:
                request = requests.get_nowait()
            except queue.Empty:
                break
            if request == _QUIT:
                root.quit()
                return
            present()
        root.after(_POLL_MS, poll)

    present()
    root.after(_POLL_MS, poll)
    try:
        root.mainloop()
    finally:
        _destroy(root)
        root = window = None
        gc.collect()  # every Tk object is freed here, on its own thread: Tcl aborts when another thread frees one


def _destroy(root) -> None:
    if root is not None:
        try:
            root.destroy()
        except Exception:
            _log.warning("the pronunciations window could not be destroyed", exc_info=True)


def _frame(root) -> int:
    """The toplevel's frame: the window Windows knows, which holds the one Tk draws in."""
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32")
    user32.GetParent.argtypes = [wintypes.HWND]
    user32.GetParent.restype = wintypes.HWND
    return user32.GetParent(root.winfo_id()) or root.winfo_id()


class PronunciationWindow:
    """What the tray holds: `show` and `stop`, from any thread. The window's thread starts at the first `show`, which
    waits for the window to be built and opens the file instead when it could not be."""

    def __init__(
        self,
        make_screen: Callable[[], Screen],
        fallback: Callable[[], None],  # what the tray item does when there is no window: open the file
        serve: Callable[[Callable[[], Screen], queue.Queue, Callable[[], None]], None] = serve_window,
        wait_seconds: float = 10.0,
    ) -> None:
        self._make_screen = make_screen
        self._fallback = fallback
        self._serve = serve
        self._wait = wait_seconds
        self._requests: queue.Queue = queue.Queue()
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._built = threading.Event()
        self._over = threading.Event()  # the thread has ended, built or not
        self._settled = threading.Event()  # either of the two

    def show(self) -> None:
        with self._lock:
            if self._thread is None:
                self._thread = threading.Thread(target=self._run, name="sloth-pronunciations", daemon=True)
                self._thread.start()
            elif self._over.is_set():
                pass  # no window, now or ever: the file instead
            elif self._built.is_set():
                self._requests.put(_SHOW)
                return
            else:
                return  # still being built, and it shows itself once it is
        self._settled.wait(self._wait)
        if not self._built.is_set() or self._over.is_set():
            self._fallback()

    def stop(self) -> None:
        with self._lock:
            thread = self._thread
        if thread is None:
            return
        self._requests.put(_QUIT)
        thread.join(timeout=2.0)

    def _ready(self) -> None:
        self._built.set()
        self._settled.set()

    def _run(self) -> None:
        try:
            self._serve(self._make_screen, self._requests, self._ready)
        except Exception:
            _log.exception("the pronunciations window stopped")
        finally:
            self._over.set()
            self._settled.set()

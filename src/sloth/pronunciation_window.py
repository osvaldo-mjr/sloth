"""The pronunciations window: tkinter as the thin shell over `pronunciation_screen`.

`Window` is the drawing, built on a toplevel it is given: by `window_thread`, the one thread Tk lives on, the first
time the tray item or the pronunciation shortcut asks for it, or by a script away from the tray. Closing it hides it,
and asking again shows it with its list read afresh from disk (on the word, when there is one). What it shows and does
is all `Screen`'s: this file only draws a `View` and hands the fields' text back. How it looks and comes to the front
is `window_look`'s, shared with the shortcuts window.
"""

from __future__ import annotations

from collections.abc import Callable

from sloth import texts
from sloth.pronunciation_screen import Screen, View
from sloth.window_look import GAP, PAD, bring_to_front, dress, place_centred, px, wrapping_label

# Pixel measures at 100%; each is multiplied by the display's scale.
_SIZE = (560, 460)
_MIN_SIZE = (460, 340)  # and never narrower than the row of buttons
_COLUMNS = (("word", 170), ("spelling", 200), ("source", 120))  # the last keeps its width; the two others share the rest


class Window:
    """The widgets on `root` (a toplevel) and what they do; `present` shows it, `hide` hides it. Tk calls only, on
    root's thread."""

    def __init__(self, root, screen: Screen, scale: float) -> None:
        import tkinter as tk
        from tkinter import ttk

        self._root, self._screen, self._scale = root, screen, scale
        self._placed = False
        self._rendering = False
        self._view: View | None = None
        px = self._px

        dress(root, texts.PRON_TITLE, scale, self.hide)

        outer = ttk.Frame(root, padding=px(PAD))
        outer.grid(row=0, column=0, sticky="nsew")
        root.columnconfigure(0, weight=1)
        root.rowconfigure(0, weight=1)
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(1, weight=1)

        wrapping_label(outer, texts.PRON_HINT).grid(row=0, column=0, sticky="ew", pady=(0, px(GAP)))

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
        fields.grid(row=2, column=0, sticky="ew", pady=(px(PAD), 0))
        fields.columnconfigure(0, weight=1, uniform="field")
        fields.columnconfigure(1, weight=1, uniform="field")
        self._word = tk.StringVar(root)
        self._spelling = tk.StringVar(root)
        for column, (label, variable) in enumerate(((texts.PRON_WORD, self._word),
                                                    (texts.PRON_SPELLING, self._spelling))):
            right = px(GAP) if column == 0 else 0
            ttk.Label(fields, text=label).grid(row=0, column=column, sticky="w", padx=(0, right))
            entry = ttk.Entry(fields, textvariable=variable)
            entry.grid(row=1, column=column, sticky="ew", padx=(0, right), pady=(px(2), 0))
            if column == 0:
                self._word_entry = entry
            else:
                self._spelling_entry = entry
        self._word.trace_add("write", self._typed)
        self._spelling.trace_add("write", self._typed)

        self._buttons = buttons = ttk.Frame(outer)
        buttons.grid(row=3, column=0, sticky="ew", pady=(px(GAP), 0))
        ttk.Button(buttons, text=texts.PRON_HEAR_TODAY, command=lambda: self._act(self._screen.hear_today)
                   ).pack(side="left")
        ttk.Button(buttons, text=texts.PRON_HEAR_THIS_WAY, command=lambda: self._act(self._screen.hear_this_way)
                   ).pack(side="left", padx=(px(GAP), 0))
        ttk.Button(buttons, text=texts.PRON_SAVE, default="active", command=self._save).pack(side="right")
        self._remove = ttk.Button(buttons, text=texts.PRON_REMOVE, command=lambda: self._act(self._screen.remove))
        self._remove.pack(side="right", padx=(0, px(GAP)))

        self._status = wrapping_label(outer)
        self._status.grid(row=4, column=0, sticky="ew", pady=(px(GAP), 0))

        root.bind("<Return>", self._save)
        root.bind("<KP_Enter>", self._save)
        root.bind("<Escape>", lambda event: self.hide())

    # --- shown and hidden ---

    def prepare(self, word: str | None = None) -> None:
        """Reads the list afresh, opened on `word` when there is one and with the fields as they were when not, and,
        the first time, sizes the window and centres it on the primary screen's work area. Draws nothing on the
        screen."""
        self._render(self._screen.open(*self._fields()) if word is None else self._screen.open_on(word))
        if not self._placed:
            self._place()
            self._placed = True

    def present(self, word: str | None = None) -> None:
        """Shows the window in front, with the list read afresh. Opened on a word, the keyboard is in the right field
        with its text selected, to type a spelling over it; otherwise (no word, or "", a selection that was not a word)
        it is in the left field."""
        self.prepare(word)
        bring_to_front(self._root)
        self.keyboard_to(spelling=bool(word))
        self._root.update_idletasks()
        if self._view is not None and self._view.selected is not None:
            self._tree.see(str(self._view.selected))

    def hide(self) -> None:
        self._root.withdraw()

    def keyboard_to(self, spelling: bool) -> None:
        """The keyboard in the right field with all its text selected, or in the left field as it was."""
        if spelling:
            self._spelling_entry.focus_set()
            self._spelling_entry.select_range(0, "end")
            self._spelling_entry.icursor("end")
        else:
            self._word_entry.focus_set()

    def _place(self) -> None:
        """Its least size, then its first size and place: centred on the primary screen's work area."""
        self._root.update_idletasks()
        place_centred(self._root, self._scale, _SIZE, _MIN_SIZE,
                      least_width=self._buttons.winfo_reqwidth() + 2 * self._px(PAD))

    # --- what the widgets do ---

    def _px(self, measure: float) -> int:
        return px(measure, self._scale)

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
        if self._view is not None and not self._view.word:
            # A save that worked empties both fields, so the next word is typed in the left one; a save refused for
            # an empty word sends the keyboard to the same field, the one its sentence names.
            self.keyboard_to(spelling=False)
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


"""The shortcuts window: tkinter as the thin shell over `shortcuts_screen`.

`ShortcutsWindow` is the drawing, built on a toplevel it is given (by `window_thread`, the first time the tray's
Shortcuts item asks for it, or by a script away from the tray): three rows, each with what the shortcut does, the
combination it has and a Change button, then Restore the defaults and the last line. What it shows and does is all
`ShortcutsScreen`'s; this file draws a `ShortcutsView`, and while a row waits it hands each key pressed, read by
`combos.read_press`, to the screen and keeps it from the window's own controls. How it looks and comes to the front is
`window_look`'s, shared with the pronunciations window.

A row waiting for keys ends when the window is hidden and when the program stops being the one in front, so the
shortcuts, all off while it waits, never stay off behind a window nobody is looking at.
"""

from __future__ import annotations

from collections.abc import Callable

from sloth import texts
from sloth.combos import read_press
from sloth.shortcuts_screen import ShortcutsScreen, ShortcutsView
from sloth.window_look import GAP, PAD, bring_to_front, dress, place_centred, px, wrapping_label

# Pixel measures at 100%; each is multiplied by the display's scale.
_SIZE = (560, 0)  # as tall as its content asks
_MIN_SIZE = (440, 0)
_ROW_GAP = 8  # above and below each row's line


class ShortcutsWindow:
    """The widgets on `root` (a toplevel) and what they do; `present` shows it, `hide` hides it. Tk calls only, on
    root's thread."""

    def __init__(self, root, screen: ShortcutsScreen, scale: float,
                 windows_key_down: Callable[[], bool] | None = None) -> None:
        from tkinter import font as tkfont
        from tkinter import ttk

        if windows_key_down is None:
            from sloth.win.keys import windows_key_down
        self._root, self._screen, self._scale = root, screen, scale
        self._windows_key_down = windows_key_down
        self._placed = False
        self._view: ShortcutsView | None = None
        px_ = self._px

        dress(root, texts.KEYS_TITLE, scale, self.hide)
        root.resizable(True, False)
        plain = tkfont.nametofont("TkDefaultFont")
        bold = plain.copy()
        bold.configure(weight="bold")
        waiting = plain.copy()
        waiting.configure(slant="italic")
        self._fonts = (bold, waiting)  # kept: a font is gone once nothing refers to it
        style = ttk.Style(root)
        style.configure("Combination.TLabel", font=bold)
        style.configure("Waiting.TLabel", font=waiting)

        outer = ttk.Frame(root, padding=px_(PAD))
        outer.grid(row=0, column=0, sticky="nsew")
        root.columnconfigure(0, weight=1)
        outer.columnconfigure(0, weight=1)

        hint = wrapping_label(outer, texts.KEYS_HINT)
        hint.grid(row=0, column=0, sticky="ew", pady=(0, px_(GAP)))

        table = ttk.Frame(outer)
        table.grid(row=1, column=0, sticky="ew")
        table.columnconfigure(0, weight=1)
        # Wide enough for the sentence a waiting row shows, so the rows do not move when one starts waiting.
        table.columnconfigure(1, minsize=max(waiting.measure(texts.KEYS_WAITING), bold.measure("Ctrl+Alt+Shift+F12"))
                              + px_(2 * GAP))
        self._combinations = []
        self._changes = []
        for index in range(3):
            line = 2 * index
            ttk.Separator(table, orient="horizontal").grid(row=line, column=0, columnspan=3, sticky="ew")
            action = ttk.Label(table, text="")
            action.grid(row=line + 1, column=0, sticky="w", pady=px_(_ROW_GAP), padx=(0, px_(GAP)))
            combination = ttk.Label(table, text="", style="Combination.TLabel")
            combination.grid(row=line + 1, column=1, sticky="w", padx=(0, px_(GAP)))
            change = ttk.Button(table, text=texts.KEYS_CHANGE, command=lambda index=index: self._change(index),
                                width=max(len(texts.KEYS_CHANGE), len(texts.KEYS_CANCEL)) + 2)  # one width for both
            change.grid(row=line + 1, column=2, sticky="e")
            self._combinations.append((action, combination))
            self._changes.append(change)
        ttk.Separator(table, orient="horizontal").grid(row=6, column=0, columnspan=3, sticky="ew")

        self._buttons = buttons = ttk.Frame(outer)
        buttons.grid(row=2, column=0, sticky="ew", pady=(px_(PAD), 0))
        self._restore = ttk.Button(buttons, text=texts.KEYS_RESTORE, command=self._restore_defaults)
        self._restore.pack(side="left")

        self._status = wrapping_label(outer)
        self._status.grid(row=3, column=0, sticky="ew", pady=(px_(GAP), 0))
        for label in (hint, self._status):  # a label that wraps anew asks for another height
            label.bind("<Configure>", lambda event: root.after_idle(self._fit_height), add=True)

        root.bind("<KeyPress>", self._key)
        root.bind("<FocusOut>", self._focus_out)

    # --- shown and hidden ---

    def present(self, argument=None) -> None:
        """Shows the window in front with the rows as the settings hold them now, the keyboard on the first Change."""
        self._render(self._screen.open())
        if not self._placed:
            self._root.update_idletasks()
            place_centred(self._root, self._scale, _SIZE, _MIN_SIZE,
                          least_width=self._buttons.winfo_reqwidth() + 2 * self._px(PAD))
            self._placed = True
        self._root.after_idle(self._fit_height)
        bring_to_front(self._root)
        self._changes[0].focus_set()

    def hide(self) -> None:
        """Hidden; a row that waited is left as it was, and the shortcuts are on again."""
        if self._view is not None and self._view.waiting is not None:
            self._render(self._screen.cancel())
        self._root.withdraw()

    # --- what the widgets do ---

    def _px(self, measure: float) -> int:
        return px(measure, self._scale)

    def _change(self, index: int) -> None:
        self._render(self._screen.change(index))
        if self._view.waiting is not None:
            self._root.focus_set()  # the keys go to the window, so Space or Enter does not press a button
        else:
            self._changes[index].focus_set()

    def _restore_defaults(self) -> None:
        self._render(self._screen.restore_defaults())

    def _key(self, event) -> str | None:
        """While a row waits, every key is the screen's and none reaches a control (no Tab, no Space on a button).
        Otherwise Esc hides the window, as in the pronunciations window, and the rest is the controls' own."""
        if self._view is None or self._view.waiting is None:
            if event.keysym == "Escape":
                self.hide()
                return "break"
            return None
        index = self._view.waiting
        self._render(self._screen.pressed(read_press(event.keysym, event.keycode, event.state,
                                                     self._windows_key_down())))
        if self._view.waiting is None:
            self._changes[index].focus_set()
        return "break"

    def _focus_out(self, event) -> None:
        self._root.after_idle(self._left_behind)

    def _left_behind(self) -> None:
        """When another program came to the front while a row waited, the row is left as it was."""
        if self._view is None or self._view.waiting is None:
            return
        try:
            focused = self._root.focus_get()
        except KeyError:  # focus in a Tk window this program does not know, which is still this program
            return
        if focused is None:
            self._render(self._screen.cancel())

    def _fit_height(self) -> None:
        """As tall as the content asks, once its labels have wrapped at the width they have: the first size was
        measured before they knew it, and the last line can wrap onto more lines later. The width is the person's."""
        root = self._root
        if self._placed and root.winfo_reqheight() != root.winfo_height():
            root.geometry(f"{root.winfo_width()}x{root.winfo_reqheight()}")

    def _render(self, view: ShortcutsView) -> None:
        for index, row in enumerate(view.rows):
            action, combination = self._combinations[index]
            action.configure(text=row.action)
            combination.configure(text=row.combination, style="Waiting.TLabel" if row.waiting else
                                  "Combination.TLabel")
            other_waits = view.waiting is not None and not row.waiting
            self._changes[index].configure(text=texts.KEYS_CANCEL if row.waiting else texts.KEYS_CHANGE)
            self._changes[index].state(["disabled"] if other_waits else ["!disabled"])
        self._restore.state(["disabled"] if view.waiting is not None else ["!disabled"])
        self._status.configure(text=view.status)
        self._view = view

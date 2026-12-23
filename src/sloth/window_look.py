"""How every Sloth window looks and comes to the front, written once for all of them: the theme and the paddings
scaled to the display, the icon, the label that wraps to its own width (a hint at the top, the status line at the
bottom), the first size and place, centred on the primary screen's work area, and a hidden window brought to the
front past the rule that keeps a background thread from taking it.

Tk calls only, on the thread Tk lives on (`window_thread`). Each window is drawn on a toplevel it is given and calls
these on it; where two windows differ, the difference is an argument.
"""

from __future__ import annotations

import base64
import io
from collections.abc import Callable

# Pixel measures at 100%; each is multiplied by the display's scale.
PAD = 12  # around a window's content, and between its blocks
GAP = 6  # between two controls side by side, and between two lines of controls
_ROW_PAD = 8  # added to the font's line height to make a row of a list
# Inside a button, a heading of a list and a field, sideways and up and down: the theme's own are fixed pixels, which a
# scaled display would leave cramped around a scaled font.
_BUTTON_PAD = (10, 3)
_HEADING_PAD = (0, 3)
_ENTRY_PAD = (4, 2)


def px(measure: float, scale: float) -> int:
    return round(measure * scale)


def dress(toplevel, title: str, scale: float, on_close: Callable[[], None]) -> None:
    """The window's title, what closing it does, the tray's icon, and the theme with its paddings scaled. The theme
    belongs to the whole Tk, so each window sets it to the same values."""
    from tkinter import font as tkfont
    from tkinter import ttk

    toplevel.title(title)
    toplevel.protocol("WM_DELETE_WINDOW", on_close)
    toplevel._sloth_icons = _icons(toplevel, scale)  # kept on the window: Tk shows an image only while it is referenced
    toplevel.iconphoto(False, *toplevel._sloth_icons)
    style = ttk.Style(toplevel)
    if "vista" in style.theme_names():
        style.theme_use("vista")
    line = tkfont.nametofont("TkDefaultFont").metrics("linespace")
    style.configure("Treeview", rowheight=line + px(_ROW_PAD, scale))
    for name, (sideways, upright) in (("TButton", _BUTTON_PAD), ("Treeview.Heading", _HEADING_PAD),
                                      ("TEntry", _ENTRY_PAD)):
        style.configure(name, padding=(px(sideways, scale), px(upright, scale)))


def wrapping_label(parent, text: str = ""):
    """A label whose text wraps at whatever width the layout gives it: a hint, or a window's last line."""
    from tkinter import ttk

    label = ttk.Label(parent, text=text, justify="left")
    label.bind("<Configure>", lambda event: label.configure(wraplength=max(event.width, 1)))
    return label


def place_centred(toplevel, scale: float, size: tuple[int, int], least: tuple[int, int], least_width: int = 0) -> None:
    """The window's least size (`least`, and never narrower than `least_width` real pixels), then its first size
    (`size`, or what its content asks when that is more) and place: centred on the primary screen's work area."""
    from sloth.win import dpi

    toplevel.update_idletasks()
    toplevel.minsize(max(least_width, px(least[0], scale)), px(least[1], scale))
    width = max(toplevel.winfo_reqwidth(), px(size[0], scale))
    height = max(toplevel.winfo_reqheight(), px(size[1], scale))
    try:
        left, top, right, bottom = dpi.work_area()
    except OSError:
        left, top, right, bottom = 0, 0, toplevel.winfo_screenwidth(), toplevel.winfo_screenheight()
    x = left + max((right - left - width) // 2, 0)
    y = top + max((bottom - top - height) // 2, 0)
    toplevel.geometry(f"{width}x{height}+{x}+{y}")


def bring_to_front(toplevel) -> None:
    """Shown, in front and with the keyboard; where the keyboard goes inside it is the window's to say after."""
    toplevel.deiconify()
    toplevel.lift()
    toplevel.attributes("-topmost", True)  # past the rule that keeps a background thread from taking the front
    toplevel.after_idle(toplevel.attributes, "-topmost", False)
    toplevel.focus_force()


def _icons(master, scale: float) -> list:
    """The tray's icon at the window's two sizes, small and large."""
    import tkinter as tk

    from sloth.tray import draw_icon

    images = []
    for size in (16, 32):
        buffer = io.BytesIO()
        draw_icon(max(round(size * scale), 16)).save(buffer, format="PNG")
        images.append(tk.PhotoImage(master=master, data=base64.b64encode(buffer.getvalue()).decode("ascii"),
                                    format="png"))
    return images

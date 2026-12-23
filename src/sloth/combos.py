"""Shortcuts as text, both ways: a key pressed in a window turned into the combination `parse_combo` reads (or the
reason it cannot be one), and a combination written the way people write it, `Ctrl+Shift+Espaço`.

Pure functions over what Tk reports of a key press, so they are tested with made-up events. Two things about Windows
are read here rather than trusted to Tk's names. Alt is not Tk's Mod1 bit there (that is Num Lock) but a bit of its
own. And the key is taken from its virtual key, not from the character it types: Shift+1 types `!` and AltGr+Q types
`/` on a Brazilian keyboard, yet a registered shortcut sees the keys 1 and Q.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from sloth import texts
from sloth.win.keys import key_name, parse_combo

# Tk's state bits on Windows: Shift and Control as on X, Alt as its own bit. Caps Lock (0x2), Num Lock (Mod1, 0x8) and
# Scroll Lock (Mod3, 0x20) are left out on purpose: they are lights, not modifiers.
_SHIFT, _CONTROL, _ALT = 0x0001, 0x0004, 0x20000
# The keys that only change another: Shift, Ctrl and Alt (either side, and as Windows also names them), the Windows
# keys and the three locks. Pressed alone they are not a combination yet, and the window keeps waiting. AltGr arrives
# as a Control and an Alt, which is how Windows registers it too.
_MODIFIER_KEYSYMS = {"Shift_L", "Shift_R", "Control_L", "Control_R", "Alt_L", "Alt_R", "Meta_L", "Meta_R",
                     "Win_L", "Win_R", "Super_L", "Super_R", "Caps_Lock", "Num_Lock", "Scroll_Lock"}
_MODIFIER_KEYCODES = {0x10, 0x11, 0x12, 0x14, 0x5B, 0x5C, 0x90, 0x91, 0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5}
_ESCAPE = 0x1B
_FUNCTION_KEYS = {f"f{n}" for n in range(1, 25)}
_COPY_CHORDS = {"ctrl+c", "ctrl+insert"}  # what parse_combo refuses, since the reader sends them itself

# How a key is written. Space and the arrows are said in the window's language; the others are written alike in both.
_SHOWN = {"enter": "Enter", "tab": "Tab", "esc": "Esc", "backspace": "Backspace", "insert": "Insert",
          "delete": "Delete", "home": "Home", "end": "End", "pageup": "Page Up", "pagedown": "Page Down"}
_SAID = {"space": "KEY_SPACE", "left": "KEY_LEFT", "up": "KEY_UP", "right": "KEY_RIGHT", "down": "KEY_DOWN"}
_MODIFIERS = (("ctrl", "Ctrl"), ("alt", "Alt"), ("shift", "Shift"), ("win", "Win"))


class Kind(Enum):
    COMBINATION = "combination"  # a key with its modifiers: `combo` holds it
    MODIFIER = "modifier"  # a modifier alone: not a combination yet
    ESCAPE = "escape"  # Esc: leave the row as it was
    REFUSED = "refused"  # not a combination a shortcut can be: `refusal` names the sentence that says why


@dataclass(frozen=True)
class Press:
    kind: Kind
    combo: str = ""  # written as parse_combo reads it; for a refused copy chord, the chord
    refusal: str = ""  # the name of a sentence in `texts`


def read_press(keysym: str, keycode: int, state: int, windows_key: bool = False) -> Press:
    """What a key press in the shortcuts window is. `keysym`, `keycode` (the virtual key, on Windows) and `state` are
    Tk's; `windows_key` says whether a Windows key is held, which Tk does not report.

    A key alone is refused, and so is Shift alone with any key but F1 to F24: registered system-wide, Shift+P would
    take every capital P typed anywhere, and Shift with an arrow or Insert is how text is selected and pasted. The
    Windows key is never offered: Windows keeps most of its combinations for itself."""
    if keysym in _MODIFIER_KEYSYMS or keycode in _MODIFIER_KEYCODES:
        return Press(Kind.MODIFIER)
    if keycode == _ESCAPE or keysym == "Escape":
        return Press(Kind.ESCAPE)
    if windows_key:
        return Press(Kind.REFUSED, refusal="KEYS_WINDOWS_KEY")
    name = key_name(keycode)
    if name is None:
        return Press(Kind.REFUSED, refusal="KEYS_NOT_A_KEY")
    held = [modifier for modifier, bit in (("ctrl", _CONTROL), ("alt", _ALT), ("shift", _SHIFT)) if state & bit]
    if not held:
        return Press(Kind.REFUSED, refusal="KEYS_NEEDS_MODIFIER")
    if held == ["shift"] and name not in _FUNCTION_KEYS:
        return Press(Kind.REFUSED, refusal="KEYS_SHIFT_TYPES")
    combo = "+".join([*held, name])
    if combo in _COPY_CHORDS:
        return Press(Kind.REFUSED, combo=combo, refusal="KEYS_COPY_CHORD")
    parse_combo(combo)  # every case it refuses is refused above; this keeps the two from drifting apart unseen
    return Press(Kind.COMBINATION, combo=combo)


def shown(combo: str) -> str:
    """`combo` as people write it, its modifiers in the order Ctrl, Alt, Shift, Win and its key in capitals:
    `ctrl+shift+space` is `Ctrl+Shift+Espaço`, or `Ctrl+Shift+Space` in English."""
    parts = [part.strip().lower() for part in combo.split("+")]
    written = [label for modifier, label in _MODIFIERS if modifier in parts]
    written += [_key_shown(part) for part in parts if part not in dict(_MODIFIERS)]
    return "+".join(written)


def _key_shown(name: str) -> str:
    if name in _SAID:
        return getattr(texts, _SAID[name])
    return _SHOWN.get(name, name.upper())


def same(one: str, other: str) -> bool:
    """Whether two settings name one combination, however each is written."""
    return parse_combo(one) == parse_combo(other)

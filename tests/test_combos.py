"""A key press in a window turned into the combination `parse_combo` reads, or refused with the sentence that says
why, from made-up Tk events; and a combination written the way people write it, in both languages."""

import pytest

from sloth import texts
from sloth.combos import Kind, read_press, same, shown
from sloth.win.keys import key_name, parse_combo

# Tk's state bits on Windows.
SHIFT, LOCK, CONTROL, NUM_LOCK, SCROLL_LOCK, ALT = 0x1, 0x2, 0x4, 0x8, 0x20, 0x20000


def combination(keysym, keycode, state, windows_key=False):
    press = read_press(keysym, keycode, state, windows_key)
    assert press.kind is Kind.COMBINATION, press
    return press.combo


def refusal(keysym, keycode, state, windows_key=False):
    press = read_press(keysym, keycode, state, windows_key)
    assert press.kind is Kind.REFUSED, press
    return press.refusal


def test_a_key_with_ctrl_and_alt_is_written_as_parse_combo_reads_it():
    assert combination("p", 0x50, CONTROL | ALT) == "ctrl+alt+p"
    assert combination("space", 0x20, CONTROL | SHIFT) == "ctrl+shift+space"


def test_the_modifiers_are_written_in_one_order_whatever_the_order_they_were_pressed_in():
    assert combination("X", 0x58, SHIFT | ALT | CONTROL) == "ctrl+alt+shift+x"


def test_the_key_is_read_from_its_virtual_key_not_from_the_character_it_types():
    assert combination("exclam", 0x31, CONTROL | SHIFT) == "ctrl+shift+1"  # Shift+1 types !, the key is still 1
    assert combination("P", 0x50, CONTROL | SHIFT) == "ctrl+shift+p"


def test_altgr_arrives_as_ctrl_and_alt_and_is_the_combination_windows_registers_for_it():
    # AltGr+Q types / on a Brazilian keyboard; Windows takes AltGr as Ctrl+Alt, and so does a registered shortcut.
    assert combination("slash", 0x51, CONTROL | ALT) == "ctrl+alt+q"


def test_alt_is_tks_own_bit_on_windows_and_mod1_is_num_lock_there():
    assert combination("p", 0x50, ALT) == "alt+p"
    assert refusal("p", 0x50, NUM_LOCK) == "KEYS_NEEDS_MODIFIER"


def test_caps_lock_num_lock_and_scroll_lock_are_not_modifiers():
    assert combination("p", 0x50, CONTROL | LOCK | NUM_LOCK | SCROLL_LOCK) == "ctrl+p"


@pytest.mark.parametrize("keysym, keycode", [
    ("Control_L", 0x11), ("Control_R", 0x11), ("Shift_L", 0x10), ("Shift_R", 0x10), ("Alt_L", 0x12),
    ("Alt_R", 0x12), ("Win_L", 0x5B), ("Win_R", 0x5C), ("Caps_Lock", 0x14), ("Num_Lock", 0x90),
    ("Scroll_Lock", 0x91), ("??", 0xA2), ("??", 0xA5),
])
def test_a_modifier_pressed_alone_is_not_a_combination_yet(keysym, keycode):
    assert read_press(keysym, keycode, CONTROL).kind is Kind.MODIFIER
    assert read_press(keysym, keycode, 0).kind is Kind.MODIFIER


@pytest.mark.parametrize("state", [0, SHIFT, CONTROL | ALT])
def test_esc_leaves_the_row_as_it_was_with_or_without_modifiers(state):
    assert read_press("Escape", 0x1B, state).kind is Kind.ESCAPE


def test_a_key_alone_is_refused():
    assert refusal("p", 0x50, 0) == "KEYS_NEEDS_MODIFIER"
    assert refusal("F5", 0x74, LOCK) == "KEYS_NEEDS_MODIFIER"


@pytest.mark.parametrize("keysym, keycode", [
    ("p", 0x50), ("1", 0x31), ("space", 0x20), ("Return", 0x0D), ("Left", 0x25), ("Insert", 0x2D),
    ("Delete", 0x2E), ("Tab", 0x09),
])
def test_shift_alone_with_a_key_that_types_or_edits_is_refused(keysym, keycode):
    # Registered system-wide, Shift+P would take every capital P typed anywhere.
    assert refusal(keysym, keycode, SHIFT) == "KEYS_SHIFT_TYPES"


def test_shift_alone_with_a_function_key_is_a_combination():
    assert combination("F5", 0x74, SHIFT) == "shift+f5"
    assert combination("F24", 0x87, SHIFT) == "shift+f24"


@pytest.mark.parametrize("keysym, keycode", [
    ("KP_0", 0x60), ("KP_Multiply", 0x6A), ("semicolon", 0xBA), ("comma", 0xBC), ("Pause", 0x13), ("App", 0x5D),
    ("Print", 0x2C),
])
def test_a_key_parse_combo_does_not_read_is_refused(keysym, keycode):
    assert refusal(keysym, keycode, CONTROL | ALT) == "KEYS_NOT_A_KEY"


def test_a_key_pressed_with_the_windows_key_is_refused():
    assert refusal("k", 0x4B, SHIFT, windows_key=True) == "KEYS_WINDOWS_KEY"


@pytest.mark.parametrize("keysym, keycode, combo", [("c", 0x43, "ctrl+c"), ("Insert", 0x2D, "ctrl+insert")])
def test_a_copy_chord_is_refused_naming_it(keysym, keycode, combo):
    press = read_press(keysym, keycode, CONTROL)
    assert (press.kind, press.refusal, press.combo) == (Kind.REFUSED, "KEYS_COPY_CHORD", combo)
    assert combination(keysym, keycode, CONTROL | SHIFT) == f"ctrl+shift+{key_name(keycode)}"


def test_every_key_parse_combo_reads_can_be_pressed_into_a_combination_it_reads():
    for keycode in range(256):
        name = key_name(keycode)
        if name is None or name == "esc":
            continue
        combo = combination("?", keycode, CONTROL | ALT)
        assert combo == f"ctrl+alt+{name}" and parse_combo(combo)[1] == keycode


def test_every_refusal_is_a_sentence_in_texts():
    for keysym, keycode, state, windows_key in [("p", 0x50, 0, False), ("p", 0x50, SHIFT, False),
                                                ("KP_0", 0x60, CONTROL, False), ("k", 0x4B, CONTROL, True),
                                                ("c", 0x43, CONTROL, False)]:
        assert refusal(keysym, keycode, state, windows_key) in texts.SENTENCES


@pytest.mark.parametrize("combo, portuguese, english", [
    ("ctrl+shift+space", "Ctrl+Shift+Espaço", "Ctrl+Shift+Space"),
    ("ctrl+alt+p", "Ctrl+Alt+P", "Ctrl+Alt+P"),
    ("Shift + Ctrl + Space", "Ctrl+Shift+Espaço", "Ctrl+Shift+Space"),
    ("alt+f12", "Alt+F12", "Alt+F12"),
    ("ctrl+pagedown", "Ctrl+Page Down", "Ctrl+Page Down"),
    ("ctrl+alt+left", "Ctrl+Alt+Seta para a esquerda", "Ctrl+Alt+Left arrow"),
    ("win+1", "Win+1", "Win+1"),
    ("shift+alt+ctrl+backspace", "Ctrl+Alt+Shift+Backspace", "Ctrl+Alt+Shift+Backspace"),
])
def test_a_combination_is_shown_as_people_write_it(monkeypatch, combo, portuguese, english):
    monkeypatch.setenv("SLOTH_LANG", "pt")
    assert shown(combo) == portuguese
    monkeypatch.setenv("SLOTH_LANG", "en")
    assert shown(combo) == english


def test_every_key_shows_with_a_capital_first():
    for keycode in range(256):
        name = key_name(keycode)
        if name is not None:
            key = shown(f"ctrl+{name}").split("+")[-1]
            assert key and key[0] == key[0].upper() and key != name or name.isdigit(), (name, key)


def test_two_ways_of_writing_one_combination_are_the_same_combination():
    assert same("ctrl+shift+space", "Shift + Ctrl + Space")
    assert not same("ctrl+shift+space", "ctrl+alt+space")

"""What the shortcuts window shows and does, without a window, over the real running shortcuts and fake listeners: its
three rows, a row waiting for keys with every shortcut off, a combination applied and saved at once or refused with
the old one still on, and the defaults put back."""

import pytest

from sloth import texts
from sloth.combos import Kind, Press
from sloth.config import Settings
from sloth.shortcuts import Shortcuts

from fake_listeners import FakeListeners


def reading():
    pass


def fixing():
    pass


def pausing():
    pass


DEFAULT = [("ctrl+alt+f", "fixing"), ("ctrl+alt+p", "pausing"), ("ctrl+shift+space", "reading")]


class Rig:
    def __init__(self, settings=None, taken=(), broken=(), unsaved=()):
        from sloth.shortcuts_screen import ShortcutsScreen

        self.settings = settings or Settings()
        self.listeners = FakeListeners(taken, broken)
        self.notices, self.saved = [], []
        self.unsaved = set(unsaved)  # settings whose saving fails
        self.shortcuts = Shortcuts(self.settings, self.listeners,
                                   {"hotkey": reading, "pronunciation_hotkey": fixing, "pause_hotkey": pausing},
                                   self.notices.append)
        self.shortcuts.start()
        self.screen = ShortcutsScreen(self.settings, self.shortcuts, self.save)

    def save(self, name):
        if name in self.unsaved:
            raise ValueError("config.json could not be read, so it was not saved over")
        self.saved.append((name, getattr(self.settings, name)))


@pytest.fixture(autouse=True)
def portuguese(monkeypatch):
    monkeypatch.setenv("SLOTH_LANG", "pt")


def combo(text):
    return Press(Kind.COMBINATION, combo=text)


def rows(view):
    return [(row.action, row.combination, row.waiting) for row in view.rows]


def test_three_rows_in_the_windows_order_each_with_what_it_does_and_its_combination():
    view = Rig().screen.open()
    assert rows(view) == [("Ler a seleção, ou parar a leitura", "Ctrl+Shift+Espaço", False),
                          ("Pausar e continuar a leitura", "Ctrl+Alt+P", False),
                          ("Abrir as pronúncias na palavra selecionada", "Ctrl+Alt+F", False)]
    assert [row.name for row in view.rows] == ["hotkey", "pause_hotkey", "pronunciation_hotkey"]
    assert view.waiting is None and view.status == texts.KEYS_APPLIES


def test_the_rows_speak_english_when_the_language_is_english(monkeypatch):
    monkeypatch.setenv("SLOTH_LANG", "en")
    view = Rig().screen.open()
    assert rows(view)[0] == ("Read the selection, or stop the reading", "Ctrl+Shift+Space", False)


def test_a_row_waiting_for_keys_says_so_and_no_shortcut_is_on_meanwhile():
    rig = Rig()
    rig.screen.open()
    view = rig.screen.change(1)
    assert view.waiting == 1 and rows(view)[1] == ("Pausar e continuar a leitura", texts.KEYS_WAITING, True)
    assert view.status == texts.KEYS_WAITING_HINT and rig.listeners.listening() == []


def test_a_modifier_alone_keeps_the_row_waiting():
    rig = Rig()
    rig.screen.change(0)
    view = rig.screen.pressed(Press(Kind.MODIFIER))
    assert view.waiting == 0 and view.status == texts.KEYS_WAITING_HINT and rig.listeners.listening() == []


def test_esc_leaves_the_row_as_it_was_and_every_shortcut_on_again():
    rig = Rig()
    rig.screen.change(0)
    view = rig.screen.pressed(Press(Kind.ESCAPE))
    assert view.waiting is None and rows(view)[0][1] == "Ctrl+Shift+Espaço" and view.status == texts.KEYS_APPLIES
    assert rig.listeners.listening() == DEFAULT and rig.saved == []


def test_a_key_that_cannot_be_a_combination_is_said_and_the_row_keeps_waiting():
    rig = Rig()
    rig.screen.change(0)
    view = rig.screen.pressed(Press(Kind.REFUSED, refusal="KEYS_NEEDS_MODIFIER"))
    assert view.waiting == 0 and view.status == texts.KEYS_NEEDS_MODIFIER and rig.listeners.listening() == []
    view = rig.screen.pressed(Press(Kind.REFUSED, combo="ctrl+c", refusal="KEYS_COPY_CHORD"))
    assert view.status == texts.KEYS_COPY_CHORD.format(shortcut="Ctrl+C") and view.waiting == 0


def test_a_combination_is_applied_at_once_saved_one_key_and_said():
    rig = Rig()
    rig.screen.change(0)
    view = rig.screen.pressed(combo("ctrl+alt+l"))
    assert view.waiting is None and rows(view)[0][1] == "Ctrl+Alt+L"
    assert view.status == texts.KEYS_SAVED.format(shortcut="Ctrl+Alt+L") == "Guardado: Ctrl+Alt+L"
    assert rig.settings.hotkey == "ctrl+alt+l" and rig.saved == [("hotkey", "ctrl+alt+l")]
    assert rig.listeners.listening() == [("ctrl+alt+f", "fixing"), ("ctrl+alt+l", "reading"),
                                         ("ctrl+alt+p", "pausing")]


def test_the_combination_another_row_has_is_refused_naming_that_row_and_the_old_one_works():
    rig = Rig()
    rig.screen.change(0)
    view = rig.screen.pressed(combo("ctrl+alt+p"))
    assert view.waiting is None and rows(view)[0][1] == "Ctrl+Shift+Espaço"
    assert view.status == texts.KEYS_SAME_AS_ROW.format(shortcut="Ctrl+Alt+P", other="Pausar e continuar a leitura")
    assert rig.settings.hotkey == "ctrl+shift+space" and rig.saved == [] and rig.listeners.listening() == DEFAULT


def test_a_combination_another_program_holds_is_refused_and_the_old_one_works():
    rig = Rig(taken={"ctrl+alt+l"})
    rig.screen.change(2)
    view = rig.screen.pressed(combo("ctrl+alt+l"))
    assert view.waiting is None and rows(view)[2][1] == "Ctrl+Alt+F"
    assert view.status == texts.KEYS_TAKEN.format(shortcut="Ctrl+Alt+L")
    assert rig.settings.pronunciation_hotkey == "ctrl+alt+f" and rig.saved == [] and rig.listeners.listening() == DEFAULT


def test_a_combination_that_fails_another_way_is_refused_and_the_old_one_works():
    rig = Rig(broken={"ctrl+alt+l"})
    rig.screen.change(2)
    view = rig.screen.pressed(combo("ctrl+alt+l"))
    assert view.status == texts.KEYS_FAILED.format(shortcut="Ctrl+Alt+L") and rig.listeners.listening() == DEFAULT


def test_a_setting_that_cannot_be_saved_puts_the_old_combination_back():
    rig = Rig(unsaved={"pause_hotkey"})
    rig.screen.change(1)
    view = rig.screen.pressed(combo("ctrl+alt+k"))
    assert view.status == texts.KEYS_UNSAVED and rows(view)[1][1] == "Ctrl+Alt+P"
    assert rig.settings.pause_hotkey == "ctrl+alt+p" and rig.listeners.listening() == DEFAULT


def test_the_rows_own_combination_pressed_again_changes_nothing():
    rig = Rig()
    rig.screen.change(1)
    view = rig.screen.pressed(combo("ctrl+alt+p"))
    assert view.waiting is None and view.status == texts.KEYS_APPLIES and rig.saved == []
    assert rig.listeners.listening() == DEFAULT


def test_change_on_the_waiting_row_again_leaves_it_as_it_was():
    rig = Rig()
    rig.screen.change(1)
    view = rig.screen.change(1)  # its button reads Cancel while it waits
    assert view.waiting is None and rig.listeners.listening() == DEFAULT


def test_keys_pressed_with_no_row_waiting_do_nothing():
    rig = Rig()
    view = rig.screen.pressed(combo("ctrl+alt+l"))
    assert view.waiting is None and rig.saved == [] and rig.settings.hotkey == "ctrl+shift+space"


def test_opening_again_while_a_row_waited_leaves_it_as_it_was_with_every_shortcut_on():
    rig = Rig()
    rig.screen.change(0)
    view = rig.screen.open()  # the window was closed while it waited, and is opened again
    assert view.waiting is None and rig.listeners.listening() == DEFAULT


def test_cancel_without_a_row_waiting_changes_nothing():
    rig = Rig()
    rig.screen.cancel()
    assert rig.listeners.listening() == DEFAULT


def test_the_defaults_are_put_back_each_saved_and_listening():
    rig = Rig(Settings(hotkey="ctrl+alt+l", pause_hotkey="ctrl+alt+k"))
    view = rig.screen.restore_defaults()
    assert [row[1] for row in rows(view)] == ["Ctrl+Shift+Espaço", "Ctrl+Alt+P", "Ctrl+Alt+F"]
    assert view.status == texts.KEYS_RESTORED
    assert sorted(rig.saved) == [("hotkey", "ctrl+shift+space"), ("pause_hotkey", "ctrl+alt+p")]
    assert rig.listeners.listening() == DEFAULT


def test_two_shortcuts_swapped_come_back_to_their_defaults():
    rig = Rig(Settings(hotkey="ctrl+alt+p", pause_hotkey="ctrl+shift+space"))
    view = rig.screen.restore_defaults()
    assert view.status == texts.KEYS_RESTORED and rig.listeners.listening() == DEFAULT


def test_defaults_already_in_place_are_not_saved_again():
    rig = Rig()
    view = rig.screen.restore_defaults()
    assert view.status == texts.KEYS_RESTORED and rig.saved == [] and rig.listeners.listening() == DEFAULT


def test_a_default_another_program_holds_is_refused_and_the_rest_come_back():
    rig = Rig(Settings(hotkey="ctrl+alt+l", pause_hotkey="ctrl+alt+k"), taken={"ctrl+shift+space"})
    view = rig.screen.restore_defaults()
    assert [row[1] for row in rows(view)] == ["Ctrl+Alt+L", "Ctrl+Alt+P", "Ctrl+Alt+F"]
    assert view.status == texts.KEYS_TAKEN.format(shortcut="Ctrl+Shift+Espaço")
    assert rig.saved == [("pause_hotkey", "ctrl+alt+p")]
    assert rig.listeners.listening() == [("ctrl+alt+f", "fixing"), ("ctrl+alt+l", "reading"),
                                         ("ctrl+alt+p", "pausing")]


def test_a_default_that_a_refused_row_still_has_is_refused_too():
    # The reading keeps Ctrl+Alt+P when Ctrl+Shift+Space is another program's, so the pause cannot have it back.
    rig = Rig(Settings(hotkey="ctrl+alt+p", pause_hotkey="ctrl+alt+k"), taken={"ctrl+shift+space"})
    view = rig.screen.restore_defaults()
    assert [row[1] for row in rows(view)] == ["Ctrl+Alt+P", "Ctrl+Alt+K", "Ctrl+Alt+F"]
    assert view.status == " ".join([
        texts.KEYS_TAKEN.format(shortcut="Ctrl+Shift+Espaço"),
        texts.KEYS_SAME_AS_ROW.format(shortcut="Ctrl+Alt+P", other="Ler a seleção, ou parar a leitura")])
    assert rig.saved == [] and (rig.settings.hotkey, rig.settings.pause_hotkey) == ("ctrl+alt+p", "ctrl+alt+k")
    assert rig.listeners.listening() == [("ctrl+alt+f", "fixing"), ("ctrl+alt+k", "pausing"),
                                         ("ctrl+alt+p", "reading")]


def test_restoring_mends_two_settings_that_named_one_combination_at_the_start():
    rig = Rig(Settings(pause_hotkey="ctrl+shift+space"))
    assert rig.listeners.listening() == [("ctrl+alt+f", "fixing"), ("ctrl+shift+space", "reading")]
    view = rig.screen.restore_defaults()
    assert view.status == texts.KEYS_RESTORED and rig.listeners.listening() == DEFAULT

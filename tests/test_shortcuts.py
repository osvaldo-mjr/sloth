"""The three running shortcuts against fake listeners: started in their order of precedence with what each says when
it cannot be, stopped while a row of the shortcuts window waits for keys and started again after, and one replaced
by another combination, the old one coming back when the new one cannot be had. No real shortcut is registered."""

import logging

import pytest

from sloth import texts
from sloth.combos import shown
from sloth.config import Settings
from sloth.shortcuts import NAMES, Shortcuts, action, start_listener
from sloth.win.keys import HotkeyTaken


class FakeListener:
    def __init__(self, combo, on_press, refusal=None):
        self.combo, self.on_press, self.refusal = combo, on_press, refusal
        self.started = self.stopped = False

    def start(self):
        if self.refusal:
            raise self.refusal
        self.started = True

    def stop(self):
        self.stopped = True


class FakeListeners:
    """Makes the listeners `Shortcuts` asks for; a combination in `taken` is refused as another program's, one in
    `broken` fails some other way."""

    def __init__(self, taken=(), broken=()):
        self.taken, self.broken = set(taken), set(broken)
        self.made = []

    def __call__(self, combo, on_press):
        refusal = HotkeyTaken(1409, "taken") if combo in self.taken else \
            TimeoutError("no answer") if combo in self.broken else None
        listener = FakeListener(combo, on_press, refusal)
        self.made.append(listener)
        return listener

    def listening(self):
        """Each combination that is on now, with its press."""
        return sorted((l.combo, l.on_press.__name__) for l in self.made if l.started and not l.stopped)


def reading():
    pass


def fixing():
    pass


def pausing():
    pass


PRESSES = {"hotkey": reading, "pronunciation_hotkey": fixing, "pause_hotkey": pausing}
DEFAULT = [("ctrl+alt+f", "fixing"), ("ctrl+alt+p", "pausing"), ("ctrl+shift+space", "reading")]


def rig(settings=None, taken=(), broken=()):
    make, notices = FakeListeners(taken, broken), []
    return Shortcuts(settings or Settings(), make, PRESSES, notices.append), make, notices


@pytest.fixture(autouse=True)
def portuguese(monkeypatch):
    monkeypatch.setenv("SLOTH_LANG", "pt")


# --- at start ---

def test_every_shortcut_is_started_in_its_order_each_with_its_own_press():
    shortcuts, make, notices = rig()
    shortcuts.start()
    assert [(l.combo, l.on_press) for l in make.made] == [
        ("ctrl+shift+space", reading), ("ctrl+alt+f", fixing), ("ctrl+alt+p", pausing)]
    assert make.listening() == DEFAULT and notices == []
    assert NAMES == ("hotkey", "pronunciation_hotkey", "pause_hotkey")


@pytest.mark.parametrize("language", ["pt", "en"])
@pytest.mark.parametrize("same", ["ctrl+shift+space", "Shift + Ctrl + Space"])
def test_when_two_settings_name_one_combination_the_earlier_keeps_it_and_the_window_is_named(monkeypatch, language,
                                                                                               same):
    monkeypatch.setenv("SLOTH_LANG", language)
    shortcuts, make, notices = rig(Settings(pronunciation_hotkey=same))
    shortcuts.start()
    assert make.listening() == [("ctrl+alt+p", "pausing"), ("ctrl+shift+space", "reading")]
    (notice,) = notices
    assert notice == texts.HOTKEY_SAME_AS_ANOTHER.format(
        hotkey=shown(same), setting=action("pronunciation_hotkey"), other=action("hotkey"))
    assert shown(same) in notice and texts.MENU_SHORTCUTS in notice and "config.json" not in notice


@pytest.mark.parametrize("language", ["pt", "en"])
@pytest.mark.parametrize("earlier", ["hotkey", "pronunciation_hotkey"])
def test_a_pause_shortcut_that_is_an_earlier_ones_is_said_and_not_started(monkeypatch, language, earlier):
    monkeypatch.setenv("SLOTH_LANG", language)
    settings = Settings()
    settings.pause_hotkey = getattr(settings, earlier)
    shortcuts, make, notices = rig(settings)
    shortcuts.start()
    assert [l.on_press for l in make.made] == [reading, fixing]
    (notice,) = notices
    assert notice == texts.HOTKEY_SAME_AS_ANOTHER.format(hotkey=shown(settings.pause_hotkey),
                                                         setting=action("pause_hotkey"), other=action(earlier))


def test_when_all_three_name_one_combination_only_the_reading_has_it_and_each_other_is_said():
    settings = Settings(pronunciation_hotkey="ctrl+shift+space", pause_hotkey="Ctrl+Shift+Space")
    shortcuts, make, notices = rig(settings)
    shortcuts.start()
    assert make.listening() == [("ctrl+shift+space", "reading")]
    assert notices == [
        texts.HOTKEY_SAME_AS_ANOTHER.format(hotkey="Ctrl+Shift+Espaço", setting=action("pronunciation_hotkey"),
                                            other=action("hotkey")),
        texts.HOTKEY_SAME_AS_ANOTHER.format(hotkey="Ctrl+Shift+Espaço", setting=action("pause_hotkey"),
                                            other=action("hotkey"))]


@pytest.mark.parametrize("language", ["pt", "en"])
def test_every_startup_notice_fits_the_balloon_even_at_its_longest(monkeypatch, language):
    # The balloon's text is a field of 256 characters, its end mark included; a longer notice raises and is not shown.
    monkeypatch.setenv("SLOTH_LANG", language)
    longest = max((action(name) for name in NAMES), key=len)
    second = sorted((action(name) for name in NAMES), key=len)[-2]
    hotkey = shown("ctrl+alt+shift+left")
    for notice in (texts.HOTKEY_SAME_AS_ANOTHER.format(hotkey=hotkey, setting=longest, other=second),
                   texts.HOTKEY_TAKEN.format(hotkey=hotkey), texts.HOTKEY_FAILED.format(hotkey=hotkey)):
        assert len(notice) < 256 and texts.MENU_SHORTCUTS in notice, notice


def test_a_shortcut_another_program_holds_is_said_and_the_others_still_work():
    shortcuts, make, notices = rig(taken={"ctrl+alt+f"})
    shortcuts.start()
    assert make.listening() == [("ctrl+alt+p", "pausing"), ("ctrl+shift+space", "reading")]
    assert notices == [texts.HOTKEY_TAKEN.format(hotkey="Ctrl+Alt+F")]


def test_a_shortcut_taken_by_another_program_sends_the_person_to_the_shortcuts_window():
    notices = []
    assert start_listener(FakeListener("ctrl+alt+f9", reading, HotkeyTaken(1409, "taken")), notices.append,
                          "ctrl+alt+f9") is False
    (notice,) = notices
    assert "Ctrl+Alt+F9" in notice and "Atalhos" in notice and "config.json" not in notice


def test_any_other_failure_of_a_shortcut_is_logged_and_said(caplog):
    notices = []
    with caplog.at_level(logging.WARNING):
        assert start_listener(FakeListener("ctrl+alt+f9", reading, TimeoutError("no answer")), notices.append,
                              "ctrl+alt+f9") is False
    assert notices == [texts.HOTKEY_FAILED.format(hotkey="Ctrl+Alt+F9")]
    assert "TimeoutError" in caplog.text


def test_a_taken_shortcut_is_said_in_english_when_the_language_is_english(monkeypatch):
    monkeypatch.setenv("SLOTH_LANG", "en")
    notices = []
    start_listener(FakeListener("ctrl+alt+f9", reading, HotkeyTaken(1409, "taken")), notices.append, "ctrl+alt+f9")
    (notice,) = notices
    assert notice.startswith("The shortcut Ctrl+Alt+F9 is already used by another program.")
    assert "Shortcuts" in notice


def test_a_listener_that_starts_says_nothing():
    notices = []
    assert start_listener(FakeListener("ctrl+alt+f9", reading), notices.append, "ctrl+alt+f9") is True
    assert notices == []


# --- while a row waits, and after ---

def test_suspended_no_shortcut_listens_and_resumed_each_listens_again_with_its_own_press():
    shortcuts, make, notices = rig()
    shortcuts.start()
    shortcuts.suspend()
    assert make.listening() == []
    shortcuts.suspend()  # a second time changes nothing
    shortcuts.resume()
    assert make.listening() == DEFAULT and notices == []


def test_stop_ends_every_shortcut_that_is_on():
    shortcuts, make, _ = rig()
    shortcuts.start()
    shortcuts.stop()
    assert make.listening() == []


def test_taking_a_combination_replaces_the_running_shortcut_and_the_setting():
    settings = Settings()
    shortcuts, make, notices = rig(settings)
    shortcuts.start()
    shortcuts.take("pause_hotkey", "ctrl+alt+k")
    assert settings.pause_hotkey == "ctrl+alt+k"
    assert make.listening() == [("ctrl+alt+f", "fixing"), ("ctrl+alt+k", "pausing"), ("ctrl+shift+space", "reading")]


def test_a_combination_another_program_holds_is_refused_and_the_old_one_listens_again():
    settings = Settings()
    shortcuts, make, notices = rig(settings, taken={"ctrl+alt+k"})
    shortcuts.start()
    with pytest.raises(HotkeyTaken):
        shortcuts.take("pause_hotkey", "ctrl+alt+k")
    assert settings.pause_hotkey == "ctrl+alt+p" and make.listening() == DEFAULT and notices == []


def test_any_other_failure_to_take_a_combination_is_raised_and_the_old_one_listens_again():
    settings = Settings()
    shortcuts, make, _ = rig(settings, broken={"ctrl+alt+k"})
    shortcuts.start()
    with pytest.raises(TimeoutError):
        shortcuts.take("hotkey", "ctrl+alt+k")
    assert settings.hotkey == "ctrl+shift+space" and make.listening() == DEFAULT


def test_taken_while_suspended_only_that_one_listens_until_the_others_are_resumed():
    settings = Settings()
    shortcuts, make, _ = rig(settings)
    shortcuts.start()
    shortcuts.suspend()
    shortcuts.take("hotkey", "ctrl+alt+l")
    assert make.listening() == [("ctrl+alt+l", "reading")]
    shortcuts.resume()
    assert make.listening() == [("ctrl+alt+f", "fixing"), ("ctrl+alt+l", "reading"), ("ctrl+alt+p", "pausing")]


def test_refused_while_suspended_nothing_listens_and_resuming_brings_the_old_one_back():
    settings = Settings()
    shortcuts, make, _ = rig(settings, taken={"ctrl+alt+l"})
    shortcuts.start()
    shortcuts.suspend()
    with pytest.raises(HotkeyTaken):
        shortcuts.take("hotkey", "ctrl+alt+l")
    assert make.listening() == []
    shortcuts.resume()
    assert make.listening() == DEFAULT


def test_a_shortcut_that_was_on_and_cannot_come_back_is_said(monkeypatch):
    shortcuts, make, notices = rig()
    shortcuts.start()
    shortcuts.suspend()
    make.taken.add("ctrl+alt+p")  # another program took it meanwhile
    shortcuts.resume()
    assert make.listening() == [("ctrl+alt+f", "fixing"), ("ctrl+shift+space", "reading")]
    assert notices == [texts.HOTKEY_TAKEN.format(hotkey="Ctrl+Alt+P")]


def test_a_shortcut_that_was_not_on_is_tried_again_quietly_when_resumed():
    shortcuts, make, notices = rig(taken={"ctrl+alt+f"})
    shortcuts.start()
    assert len(notices) == 1
    shortcuts.suspend()
    shortcuts.resume()
    assert len(notices) == 1  # still taken: said once, at start
    shortcuts.suspend()
    make.taken.clear()  # the other program let it go
    shortcuts.resume()
    assert make.listening() == DEFAULT and len(notices) == 1


def test_a_setting_that_names_an_earlier_ones_combination_stays_off_when_resumed():
    shortcuts, make, notices = rig(Settings(pause_hotkey="ctrl+shift+space"))
    shortcuts.start()
    shortcuts.suspend()
    shortcuts.resume()
    assert make.listening() == [("ctrl+alt+f", "fixing"), ("ctrl+shift+space", "reading")] and len(notices) == 1


def test_what_each_shortcut_does_is_said_in_the_windows_words(monkeypatch):
    assert [action(name) for name in NAMES] == [
        "Ler a seleção, ou parar a leitura", "Abrir as pronúncias na palavra selecionada",
        "Pausar e continuar a leitura"]
    monkeypatch.setenv("SLOTH_LANG", "en")
    assert action("pause_hotkey") == "Pause and go on with the reading"

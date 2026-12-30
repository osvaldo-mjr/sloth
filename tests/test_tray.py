"""The tray menu as data and the files its entries open, without a real tray."""

import pytest

from sloth import texts
from sloth.config import CHATTERBOX, KOKORO, Settings
from sloth.tray import (SPEEDS, TRAY_ICON, MenuEntry, Tray, menu_entries, open_last_reading, open_pronunciations,
                        open_settings, pystray_items, refreshed_when_opened)


def build(settings=None, voices=("pf_dora", "pm_alex"), english_voices=("af_heart", "bf_emma"), startup_on=False,
          calls=None, engine=KOKORO, installed=False):
    calls = calls if calls is not None else []
    entries = menu_entries(
        settings or Settings(), list(voices), list(english_voices), engine, installed, startup_on,
        lambda s: calls.append(("speed", s)), lambda v: calls.append(("voice", v)),
        lambda: calls.append("chatterbox"),
        lambda v: calls.append(("english voice", v)),
        lambda: calls.append("pron"), lambda: calls.append("keys"), lambda: calls.append("last"),
        lambda: calls.append("startup"), lambda: calls.append("quit"),
    )
    return entries, calls


def test_menu_has_the_labels_of_the_brief_in_order(monkeypatch):
    monkeypatch.setenv("SLOTH_LANG", "pt")
    entries, _ = build()
    assert [e.label for e in entries] == ["Velocidade", "Voz", "Voz para inglês", "Abrir as pronúncias", "Atalhos",
                                          "Ver a última leitura", "Abrir com o Windows", "Sair"]


def test_menu_is_in_english_when_the_language_is_english(monkeypatch):
    monkeypatch.setenv("SLOTH_LANG", "en")
    entries, _ = build(voices=())
    assert [e.label for e in entries] == ["Speed", "Voice", "Voice for English", "Open pronunciations", "Shortcuts",
                                          "See the last reading", "Start with Windows", "Quit"]
    assert [c.label for c in entries[0].children][:2] == ["1.0", "1.1"]
    assert [c.label for c in entries[1].children] == ["No voices available"]


def test_speeds_run_from_1_0_to_2_0_with_a_comma_and_the_current_one_checked(monkeypatch):
    monkeypatch.setenv("SLOTH_LANG", "pt")
    entries, calls = build(Settings(speed=1.3))
    speeds = entries[0].children
    assert [c.label for c in speeds] == ["1,0", "1,1", "1,2", "1,3", "1,4", "1,5", "1,6", "1,7", "1,8", "1,9", "2,0"]
    assert [c.label for c in speeds if c.checked] == ["1,3"]
    speeds[5].action()
    assert calls == [("speed", 1.5)] and len(SPEEDS) == 11


def test_no_speed_is_checked_when_the_setting_is_between_steps():
    entries, _ = build(Settings(speed=1.35))
    assert not any(c.checked for c in entries[0].children)


def test_voices_list_the_engines_and_the_current_one_is_checked():
    entries, calls = build(Settings(voice="pm_alex"))
    voices = entries[1].children
    assert [(v.label, v.checked) for v in voices] == [("pf_dora", False), ("pm_alex", True)]
    voices[0].action()
    assert calls == [("voice", "pf_dora")]


def test_no_voices_shows_one_disabled_line():
    entries, _ = build(voices=())
    (only,) = entries[1].children
    assert only.label == texts.MENU_NO_VOICES and only.action is None


@pytest.mark.parametrize("language, none", [
    ("pt", "Nenhuma: ler tudo com a voz em português"), ("en", "None: read everything with the Portuguese voice")])
def test_the_english_voices_follow_a_none_entry_and_the_chosen_one_is_marked(monkeypatch, language, none):
    monkeypatch.setenv("SLOTH_LANG", language)
    entries, calls = build(Settings(english_voice="bf_emma"))
    english = entries[2].children
    assert [(v.label, v.checked) for v in english] == [(none, False), ("af_heart", False), ("bf_emma", True)]
    english[1].action()
    english[0].action()
    assert calls == [("english voice", "af_heart"), ("english voice", "")]


def test_none_is_marked_when_english_reading_is_off_and_the_voice_submenu_keeps_the_portuguese_voices():
    entries, _ = build(Settings(english_voice=""))
    assert [v.checked for v in entries[2].children] == [True, False, False]
    assert [v.label for v in entries[1].children] == ["pf_dora", "pm_alex"]


def test_with_no_english_voices_listed_none_is_still_offered():
    entries, _ = build(english_voices=())
    (only,) = entries[2].children
    assert only.label == texts.MENU_NO_ENGLISH_VOICE and only.action is not None and only.checked is False


def test_the_second_voice_is_offered_after_kokoros_only_when_it_is_installed():
    assert [v.label for v in build()[0][1].children] == ["pf_dora", "pm_alex"]
    entries, calls = build(installed=True)
    assert [(v.label, v.checked) for v in entries[1].children] == [
        ("pf_dora", True), ("pm_alex", False), (texts.MENU_CHATTERBOX, False)]
    entries[1].children[2].action()
    assert calls == ["chatterbox"]


def test_with_the_second_voice_in_use_it_alone_is_marked_and_it_reads_english_itself():
    entries, _ = build(engine=CHATTERBOX, installed=True)
    assert [v.checked for v in entries[1].children] == [False, False, True]
    (only,) = entries[2].children
    assert (only.label, only.action, only.checked) == (texts.MENU_CHATTERBOX_READS_ENGLISH, None, None)


def test_while_kokoro_stands_in_for_the_second_voice_the_voice_that_reads_is_the_one_marked():
    entries, _ = build(Settings(engine=CHATTERBOX), engine=KOKORO)
    assert [v.checked for v in entries[1].children] == [True, False] and len(entries[2].children) == 3


def test_startup_mark_follows_the_registry_and_each_entry_calls_its_action():
    entries, calls = build(startup_on=True)
    assert entries[6].checked is True
    for entry in entries[3:]:
        entry.action()
    assert calls == ["pron", "keys", "last", "startup", "quit"]


def test_the_settings_file_is_opened_and_made_with_the_starting_values_when_missing(tmp_path):
    import json

    path, opened, notices = tmp_path / "sub" / "config.json", [], []
    open_settings(path, notices.append, opened.append)
    assert opened == [str(path)] and notices == []
    assert json.loads(path.read_text(encoding="utf-8"))["pause_hotkey"] == "ctrl+alt+p"


def test_an_existing_settings_file_is_opened_as_it_is(tmp_path):
    path = tmp_path / "config.json"
    path.write_text('{"hotkey": "ctrl+alt+l"}', encoding="utf-8")
    open_settings(path, lambda m: None, lambda p: None)
    assert path.read_text(encoding="utf-8") == '{"hotkey": "ctrl+alt+l"}'


def test_a_settings_file_that_cannot_be_opened_is_a_notice_not_a_crash(tmp_path):
    notices = []

    def broken(path):
        raise OSError("no editor")

    open_settings(tmp_path / "config.json", notices.append, broken)
    assert notices == [texts.CANNOT_OPEN]


def test_pronunciation_file_is_created_with_an_explanation_and_opened(tmp_path, monkeypatch):
    monkeypatch.setenv("SLOTH_LANG", "pt")
    path = tmp_path / "sub" / "pronuncias.txt"
    opened, notices = [], []
    open_pronunciations(path, notices.append, opened.append)
    assert opened == [str(path)] and notices == []
    assert path.read_text(encoding="utf-8") == texts.PRONUNCIATIONS_HEADER and "escrito = falado" in texts.PRONUNCIATIONS_HEADER


def test_pronunciation_file_is_explained_in_english_when_the_language_is_english(tmp_path, monkeypatch):
    monkeypatch.setenv("SLOTH_LANG", "en")
    path = tmp_path / "pronuncias.txt"
    open_pronunciations(path, lambda m: None, lambda p: None)
    content = path.read_text(encoding="utf-8")
    assert "written = spoken" in content and "# RAM = ram" in content
    assert all(line.startswith("#") for line in content.splitlines())


def test_an_existing_pronunciation_file_is_not_overwritten(tmp_path):
    path = tmp_path / "p.txt"
    path.write_text("ram = rém\n", encoding="utf-8")
    open_pronunciations(path, lambda m: None, lambda p: None)
    assert path.read_text(encoding="utf-8") == "ram = rém\n"


def test_opening_failure_is_a_notice_not_a_crash(tmp_path):
    notices = []

    def broken(path):
        raise OSError("no editor")

    open_pronunciations(tmp_path / "p.txt", notices.append, broken)
    assert notices == [texts.CANNOT_OPEN]


def test_last_reading_opens_when_it_exists_and_says_so_when_it_does_not(tmp_path):
    path, opened, notices = tmp_path / "u.txt", [], []
    open_last_reading(path, notices.append, opened.append)
    assert opened == [] and notices == [texts.NO_LAST_READING]
    path.write_text("x", encoding="utf-8")
    open_last_reading(path, notices.append, opened.append)
    assert opened == [str(path)]


def test_a_submenu_of_one_line_that_cannot_be_pressed_still_opens_to_show_it():
    entries = [MenuEntry("English", children=(MenuEntry("reads it itself"),)), MenuEntry("Quit", lambda: None)]
    parent, quit_ = pystray_items(entries)
    (line,) = parent.submenu.items
    assert parent.enabled and line.text == "reads it itself" and not line.enabled and quit_.enabled


def test_the_menu_is_built_again_when_it_is_about_to_open():
    import pystray

    class Base:
        def __init__(self):
            self.log = []

        def update_menu(self):
            self.log.append("built")

        def _on_notify(self, wparam, lparam):
            self.log.append("shown")

    icon = refreshed_when_opened(Base)()
    icon._on_notify(0, 0x0205)  # WM_RBUTTONUP: what opens it
    assert icon.log == ["built", "shown"]
    icon._on_notify(0, 0x0200)  # WM_MOUSEMOVE
    assert icon.log == ["built", "shown", "shown"]
    assert callable(pystray.Icon._on_notify)  # what it stands on in the library is still there


def test_a_menu_that_cannot_be_built_again_does_not_end_the_icon():
    class Base:
        shown = False

        def update_menu(self):
            raise OSError("no folder")

        def _on_notify(self, wparam, lparam):
            self.shown = True

    icon = refreshed_when_opened(Base)()
    icon._on_notify(0, 0x0205)
    assert icon.shown


def test_notices_before_the_icon_are_kept():
    tray = Tray()
    tray.notify("cedo")
    assert tray._waiting == ["cedo"]


def test_the_tray_is_given_the_small_drawing_at_the_size_the_library_loads():
    from sloth.icon import SMALL

    assert TRAY_ICON == 32 and TRAY_ICON in SMALL

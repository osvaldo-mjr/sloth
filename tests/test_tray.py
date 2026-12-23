"""The tray menu as data, the files its entries open, and the icon, without a real tray."""

from sloth import texts
from sloth.config import Settings
from sloth.tray import SPEEDS, Tray, draw_icon, menu_entries, open_last_reading, open_pronunciations, open_settings


def build(settings=None, voices=("pf_dora", "pm_alex"), startup_on=False, calls=None):
    calls = calls if calls is not None else []
    entries = menu_entries(
        settings or Settings(), list(voices), startup_on,
        lambda s: calls.append(("speed", s)), lambda v: calls.append(("voice", v)),
        lambda: calls.append("pron"), lambda: calls.append("keys"), lambda: calls.append("last"),
        lambda: calls.append("startup"), lambda: calls.append("quit"),
    )
    return entries, calls


def test_menu_has_the_labels_of_the_brief_in_order(monkeypatch):
    monkeypatch.setenv("SLOTH_LANG", "pt")
    entries, _ = build()
    assert [e.label for e in entries] == ["Velocidade", "Voz", "Abrir as pronúncias", "Atalhos", "Ver a última leitura",
                                          "Abrir com o Windows", "Sair"]


def test_menu_is_in_english_when_the_language_is_english(monkeypatch):
    monkeypatch.setenv("SLOTH_LANG", "en")
    entries, _ = build(voices=())
    assert [e.label for e in entries] == ["Speed", "Voice", "Open pronunciations", "Shortcuts", "See the last reading",
                                          "Start with Windows", "Quit"]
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


def test_startup_mark_follows_the_registry_and_each_entry_calls_its_action():
    entries, calls = build(startup_on=True)
    assert entries[5].checked is True
    for entry in entries[2:]:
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


def test_notices_before_the_icon_are_kept_and_the_icon_is_drawn():
    tray = Tray()
    tray.notify("cedo")
    assert tray._waiting == ["cedo"]
    image = draw_icon()
    assert image.size == (64, 64) and image.getpixel((32, 32))[3] == 255

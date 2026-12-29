"""Loading and saving the settings: defaults, round trip, each bad value falling back alone, the file written at the
first start, and a save from the tray that leaves a hand edit alone."""
import json

import pytest

from sloth.config import (COPY_CHORDS, PAUSE_NAMES, Settings, load_settings, save_setting, save_settings,
                          write_defaults)


def ok(combo: str) -> bool:
    return combo.count("+") >= 1 and not combo.startswith("bad")


def load(path):
    return load_settings(path, valid_hotkey=ok)


def write(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")


def test_missing_file_gives_defaults_and_no_flag(tmp_path):
    settings, bad = load(tmp_path / "config.json")
    assert settings == Settings() and bad is False
    assert settings.speed == 1.3 and settings.voice == "pf_dora"
    assert settings.pauses_ms == {"clause": 120, "sentence": 250, "line": 350, "item": 350,
                                  "cell": 200, "paragraph": 600, "heading": 800, "end": 0}


def test_defaults_are_not_shared_between_instances():
    a, b = Settings(), Settings()
    a.pauses_ms["clause"] = 1
    assert b.pauses_ms["clause"] == 120


def test_round_trip(tmp_path):
    path = tmp_path / "sub" / "config.json"
    s = Settings(speed=1.8, voice="pm_alex", idle_minutes=0, hotkey="ctrl+alt+f9",
                 pronunciation_hotkey="ctrl+alt+f10", pause_hotkey="ctrl+alt+f11", keep_last_reading=False)
    s.pauses_ms["sentence"] = 400
    save_settings(path, s)
    assert load(path) == (s, False)
    assert [p.name for p in path.parent.iterdir()] == ["config.json"]


def test_garbage_file_gives_all_defaults_and_the_flag(tmp_path):
    path = tmp_path / "config.json"
    path.write_text("{not json", encoding="utf-8")
    assert load(path) == (Settings(), True)
    path.write_text("[1, 2]", encoding="utf-8")
    assert load(path) == (Settings(), True)


def test_each_bad_value_falls_back_alone(tmp_path):
    path = tmp_path / "config.json"
    cases = [
        ("speed", 9, "speed"), ("speed", 0.1, "speed"), ("speed", "fast", "speed"),
        ("speed", True, "speed"), ("idle_minutes", -1, "idle_minutes"),
        ("idle_minutes", "x", "idle_minutes"), ("engine", "piper", "engine"), ("engine", "", "engine"),
        ("engine", None, "engine"), ("engine", ["kokoro"], "engine"),
        ("chatterbox_idle_minutes", -1, "chatterbox_idle_minutes"),
        ("chatterbox_idle_minutes", "x", "chatterbox_idle_minutes"),
        ("voice", "", "voice"), ("voice", 3, "voice"),
        ("language", "", "language"), ("hotkey", "bad+x", "hotkey"), ("hotkey", 5, "hotkey"),
        ("pronunciation_hotkey", "bad+x", "pronunciation_hotkey"), ("pronunciation_hotkey", "", "pronunciation_hotkey"),
        ("pronunciation_hotkey", 5, "pronunciation_hotkey"),
        ("pause_hotkey", "bad+x", "pause_hotkey"), ("pause_hotkey", "", "pause_hotkey"), ("pause_hotkey", 5, "pause_hotkey"),
        ("keep_last_reading", 1, "keep_last_reading"),
    ]
    for key, value, field in cases:
        write(path, {"speed": 2.0, "voice": "pm_alex", key: value})
        settings, bad = load(path)
        assert bad is True, (key, value)
        assert getattr(settings, field) == getattr(Settings(), field), (key, value)
        if key != "speed":
            assert settings.speed == 2.0
        if key != "voice":
            assert settings.voice == "pm_alex"


def test_pauses(tmp_path):
    path = tmp_path / "config.json"
    write(path, {"pauses_ms": {"sentence": 300}})
    s, bad = load(path)
    assert bad is False and s.pauses_ms["sentence"] == 300 and s.pauses_ms["clause"] == 120
    write(path, {"pauses_ms": {"nope": 5, "clause": 10}})
    s, bad = load(path)
    assert bad is True and "nope" not in s.pauses_ms and s.pauses_ms["clause"] == 10
    for value in (-1, 5001, 1.5, "7", True):
        write(path, {"pauses_ms": {"line": value}})
        s, bad = load(path)
        assert bad is True and s.pauses_ms["line"] == 350
    write(path, {"pauses_ms": [1]})
    assert load(path)[1] is True


def test_unknown_keys_are_ignored_and_not_saved(tmp_path):
    path = tmp_path / "config.json"
    write(path, {"speed": 1.5, "mystery": 1})
    s, bad = load(path)
    assert bad is False and s.speed == 1.5
    save_settings(path, s)
    assert "mystery" not in json.loads(path.read_text(encoding="utf-8"))


def test_boundaries_are_accepted(tmp_path):
    path = tmp_path / "config.json"
    write(path, {"speed": 0.5, "idle_minutes": 0})
    assert load(path) == (Settings(speed=0.5, idle_minutes=0), False)
    write(path, {"speed": 2.0})
    assert load(path)[0].speed == 2.0


def test_a_speed_above_two_is_refused_because_the_voice_refuses_it(tmp_path):
    path = tmp_path / "config.json"
    for speed in (2.01, 2.4, 2.5):
        write(path, {"speed": speed})
        assert load(path) == (Settings(), True), speed


def test_a_file_saved_with_a_byte_order_mark_is_read(tmp_path):
    path = tmp_path / "config.json"
    path.write_bytes(b"\xef\xbb\xbf" + json.dumps({"speed": 1.5, "hotkey": "ctrl+alt+f9"}).encode())
    assert load(path) == (Settings(speed=1.5, hotkey="ctrl+alt+f9"), False)


def test_the_copy_chord(tmp_path):
    path = tmp_path / "config.json"
    assert Settings().copy_chord == "ctrl+c"
    write(path, {"copy_chord": "ctrl+insert"})
    assert load(path) == (Settings(copy_chord="ctrl+insert"), False)
    for value in ("ctrl+v", "", 3, "Ctrl+Insert"):
        write(path, {"copy_chord": value})
        assert load(path) == (Settings(), True), value


def test_the_copy_chords_accepted_are_the_ones_the_keyboard_can_send():
    from sloth.win import keys

    assert set(COPY_CHORDS) == set(keys._CHORDS)


def test_pause_names_are_the_pauses_of_the_reader():
    from sloth.speech.segments import Pause

    assert PAUSE_NAMES == tuple(pause.value for pause in Pause)
    assert set(Settings().pauses_ms) == set(PAUSE_NAMES)


def test_defaults_are_written_when_there_is_no_file(tmp_path):
    path = tmp_path / "Sloth" / "config.json"
    write_defaults(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data == {"speed": 1.3, "voice": "pf_dora", "english_voice": "af_heart", "language": "pt-br", "idle_minutes": 5,
                    "engine": "kokoro", "chatterbox_idle_minutes": 30,
                    "hotkey": "ctrl+shift+space", "pronunciation_hotkey": "ctrl+alt+f", "pause_hotkey": "ctrl+alt+p",
                    "copy_chord": "ctrl+c", "keep_last_reading": True,
                    "pauses_ms": {"clause": 120, "sentence": 250, "line": 350, "item": 350, "cell": 200,
                                  "paragraph": 600, "heading": 800, "end": 0}}
    assert load(path) == (Settings(), False)


def test_the_pronunciation_shortcut_starts_at_ctrl_alt_f_and_a_file_without_it_uses_that(tmp_path):
    path = tmp_path / "config.json"
    assert Settings().pronunciation_hotkey == "ctrl+alt+f"
    write(path, {"hotkey": "ctrl+shift+space"})  # a file written before the setting existed
    assert load(path) == (Settings(), False)
    write(path, {"pronunciation_hotkey": "ctrl+alt+p"})
    assert load(path) == (Settings(pronunciation_hotkey="ctrl+alt+p"), False)


def test_the_pronunciation_shortcut_is_checked_by_the_keys_module_like_the_reading_one(tmp_path):
    path = tmp_path / "config.json"
    for refused in ("ctrl+c", "ctrl+banana", "f"):
        write(path, {"pronunciation_hotkey": refused})
        assert load_settings(path) == (Settings(), True), refused


def test_the_pause_shortcut_starts_at_ctrl_alt_p_and_a_file_without_it_uses_that(tmp_path):
    path = tmp_path / "config.json"
    assert Settings().pause_hotkey == "ctrl+alt+p"
    write(path, {"hotkey": "ctrl+shift+space"})  # a file written before the setting existed, like the owner's
    assert load(path) == (Settings(), False)
    write(path, {"pause_hotkey": "ctrl+alt+f9"})
    assert load(path) == (Settings(pause_hotkey="ctrl+alt+f9"), False)


def test_the_pause_shortcut_is_checked_by_the_keys_module_like_the_other_two(tmp_path):
    path = tmp_path / "config.json"
    for refused in ("ctrl+c", "ctrl+banana", "p"):
        write(path, {"pause_hotkey": refused})
        assert load_settings(path) == (Settings(), True), refused


def test_the_english_voice_starts_at_af_heart_and_a_file_without_it_uses_that(tmp_path):
    path = tmp_path / "config.json"
    assert Settings().english_voice == "af_heart"
    write(path, {"voice": "pm_alex"})  # a file written before the setting existed, like the owner's
    assert load(path) == (Settings(voice="pm_alex"), False)
    write(path, {"english_voice": "bf_emma"})
    assert load(path) == (Settings(english_voice="bf_emma"), False)


def test_the_engine_starts_as_kokoro_and_either_of_the_two_is_accepted(tmp_path):
    path = tmp_path / "config.json"
    assert Settings().engine == "kokoro" and Settings().chatterbox_idle_minutes == 30
    write(path, {"engine": "chatterbox", "chatterbox_idle_minutes": 0})
    assert load(path) == (Settings(engine="chatterbox", chatterbox_idle_minutes=0), False)
    write(path, {"engine": "kokoro", "chatterbox_idle_minutes": 7.5})
    assert load(path) == (Settings(chatterbox_idle_minutes=7.5), False)


def test_an_empty_english_voice_is_accepted_and_turns_english_reading_off(tmp_path):
    path = tmp_path / "config.json"
    write(path, {"english_voice": ""})
    assert load(path) == (Settings(english_voice=""), False)


@pytest.mark.parametrize("value", [3, None, True, ["af_heart"], {"name": "af_heart"}])
def test_an_english_voice_that_is_not_text_is_reported_and_falls_back_alone(tmp_path, value):
    path = tmp_path / "config.json"
    write(path, {"english_voice": value, "speed": 1.5})
    assert load(path) == (Settings(speed=1.5), True)


def test_the_english_voice_is_saved_alone_like_the_others(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"hotkey": "ctrl+alt+f9"}), encoding="utf-8")
    save_setting(path, Settings(english_voice=""), "english_voice")
    assert json.loads(path.read_text(encoding="utf-8")) == {"hotkey": "ctrl+alt+f9", "english_voice": ""}
    s = Settings(english_voice="bm_george")
    save_settings(path, s)
    assert load(path) == (s, False)


def test_defaults_never_overwrite_a_file_that_is_there(tmp_path):
    path = tmp_path / "config.json"
    path.write_text("{meu arquivo", encoding="utf-8")
    write_defaults(path)
    assert path.read_text(encoding="utf-8") == "{meu arquivo"


def test_saving_one_setting_keeps_what_was_edited_by_hand_meanwhile(tmp_path):
    path = tmp_path / "config.json"
    in_memory = Settings()
    save_settings(path, in_memory)
    edited = json.loads(path.read_text(encoding="utf-8"))
    edited["hotkey"], edited["pauses_ms"]["sentence"], edited["note"] = "ctrl+alt+f9", 400, "mine"
    path.write_text(json.dumps(edited), encoding="utf-8")
    in_memory.speed = 1.6
    save_setting(path, in_memory, "speed")
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved == {**edited, "speed": 1.6}
    assert [p.name for p in tmp_path.iterdir()] == ["config.json"]


def test_saving_one_setting_reads_a_byte_order_mark(tmp_path):
    path = tmp_path / "config.json"
    path.write_bytes(b"\xef\xbb\xbf" + json.dumps({"hotkey": "ctrl+alt+f9"}).encode())
    save_setting(path, Settings(voice="pm_alex"), "voice")
    assert json.loads(path.read_text(encoding="utf-8")) == {"hotkey": "ctrl+alt+f9", "voice": "pm_alex"}


def test_saving_one_setting_without_a_file_writes_them_all(tmp_path):
    path = tmp_path / "config.json"
    save_setting(path, Settings(speed=1.7), "speed")
    assert load(path) == (Settings(speed=1.7), False)


def test_saving_one_setting_never_overwrites_a_file_it_cannot_read(tmp_path):
    path = tmp_path / "config.json"
    for broken in ("{a meio caminho", "[1, 2]"):
        path.write_text(broken, encoding="utf-8")
        with pytest.raises(ValueError):
            save_setting(path, Settings(speed=1.7), "speed")
        assert path.read_text(encoding="utf-8") == broken


def test_default_checker_uses_parse_combo_from_the_keys_module(tmp_path, monkeypatch):
    import sys
    import types

    def parse_combo(combo):
        if combo != "ctrl+alt+f9":
            raise ValueError(combo)
        return (0, 0)

    fake = types.ModuleType("sloth.win.keys")
    fake.parse_combo = parse_combo
    monkeypatch.setitem(sys.modules, "sloth.win.keys", fake)
    path = tmp_path / "config.json"
    write(path, {"hotkey": "ctrl+alt+f9"})
    assert load_settings(path) == (Settings(hotkey="ctrl+alt+f9"), False)
    write(path, {"hotkey": "nonsense"})
    assert load_settings(path) == (Settings(), True)

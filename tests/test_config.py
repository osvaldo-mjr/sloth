"""Loading and saving the settings: defaults, round trip, and each bad value falling back alone."""
import json

from sloth.config import Settings, load_settings, save_settings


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
                 keep_last_reading=False)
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
        ("idle_minutes", "x", "idle_minutes"), ("voice", "", "voice"), ("voice", 3, "voice"),
        ("language", "", "language"), ("hotkey", "bad+x", "hotkey"), ("hotkey", 5, "hotkey"),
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
    write(path, {"speed": 2.5})
    assert load(path)[0].speed == 2.5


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

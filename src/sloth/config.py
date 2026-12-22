"""The owner's settings: reading them leniently from config.json and saving them atomically."""
import json
import os
from collections.abc import Callable
from dataclasses import dataclass, field, fields
from pathlib import Path

PAUSE_NAMES = ("clause", "sentence", "line", "item", "cell", "paragraph", "heading", "end")


def _default_pauses() -> dict[str, int]:
    return {"clause": 120, "sentence": 250, "line": 350, "item": 350,
            "cell": 200, "paragraph": 600, "heading": 800, "end": 0}


@dataclass
class Settings:
    speed: float = 1.3
    voice: str = "pf_dora"
    language: str = "pt-br"
    idle_minutes: float = 5
    hotkey: str = "ctrl+shift+space"
    keep_last_reading: bool = True
    pauses_ms: dict[str, int] = field(default_factory=_default_pauses)


def _number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _text(v) -> bool:
    return isinstance(v, str) and v != ""


def _default_hotkey_check(combo: str) -> bool:
    from sloth.win.keys import parse_combo
    try:
        parse_combo(combo)
    except ValueError:
        return False
    return True


def load_settings(path: Path, valid_hotkey: Callable[[str], bool] | None = None) -> tuple[Settings, bool]:
    """Return (settings, True when the file existed and some of it could not be used)."""
    settings = Settings()
    if not path.exists():
        return settings, False
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return settings, True
    if not isinstance(data, dict):
        return settings, True
    check = valid_hotkey or _default_hotkey_check
    rules: dict[str, Callable] = {
        "speed": lambda v: _number(v) and 0.5 <= v <= 2.5,
        "idle_minutes": lambda v: _number(v) and v >= 0,
        "voice": _text,
        "language": _text,
        "hotkey": lambda v: _text(v) and check(v),
        "keep_last_reading": lambda v: isinstance(v, bool),
    }
    bad = False
    for name, accepts in rules.items():
        if name in data:
            if accepts(data[name]):
                setattr(settings, name, data[name])
            else:
                bad = True
    if "pauses_ms" in data:
        pauses = data["pauses_ms"]
        if not isinstance(pauses, dict):
            bad = True
        else:
            for name, value in pauses.items():
                if name not in PAUSE_NAMES:
                    bad = True
                elif isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 5000:
                    settings.pauses_ms[name] = value
                else:
                    bad = True
    return settings, bad


def save_settings(path: Path, settings: Settings) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {f.name: getattr(settings, f.name) for f in fields(Settings)}
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(temporary, path)

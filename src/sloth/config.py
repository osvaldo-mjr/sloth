"""The owner's settings: reading them leniently from config.json, writing the defaults the first time, and saving them
atomically, one changed key at a time so a hand edit made meanwhile is kept."""
import json
import os
from collections.abc import Callable
from dataclasses import dataclass, field, fields
from pathlib import Path

PAUSE_NAMES = ("clause", "sentence", "line", "item", "cell", "paragraph", "heading", "end")
COPY_CHORDS = ("ctrl+c", "ctrl+insert")  # what the keyboard module can send to copy the selection
KOKORO, CHATTERBOX = ENGINES = ("kokoro", "chatterbox")  # the voices' programs (`voice/choice.py`)
MIN_SPEED, MAX_SPEED = 0.5, 2.0  # kokoro-onnx refuses anything outside


def _default_pauses() -> dict[str, int]:
    return {"clause": 120, "sentence": 250, "line": 350, "item": 350,
            "cell": 200, "paragraph": 600, "heading": 800, "end": 0}


@dataclass
class Settings:
    speed: float = 1.3
    engine: str = KOKORO  # which of the two reads
    voice: str = "pf_dora"  # Kokoro's, reads Portuguese
    english_voice: str = "af_heart"  # reads a passage in English; "" reads everything with `voice`
    language: str = "pt-br"  # the phonemizer's language for `voice`
    idle_minutes: float = 5  # Kokoro's
    chatterbox_idle_minutes: float = 30  # longer: loading it again takes half a minute
    hotkey: str = "ctrl+shift+space"  # reads the selection
    pronunciation_hotkey: str = "ctrl+alt+f"  # opens the pronunciations window on the selected word
    pause_hotkey: str = "ctrl+alt+p"  # pauses the reading, and goes on with it
    copy_chord: str = "ctrl+c"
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


def _read(path: Path):
    """The file's JSON, read with or without a byte order mark (Windows PowerShell 5.1 writes one)."""
    return json.loads(path.read_text(encoding="utf-8-sig"))


def load_settings(path: Path, valid_hotkey: Callable[[str], bool] | None = None) -> tuple[Settings, bool]:
    """Return (settings, True when the file existed and some of it could not be used)."""
    settings = Settings()
    if not path.exists():
        return settings, False
    try:
        data = _read(path)
    except (OSError, ValueError):
        return settings, True
    if not isinstance(data, dict):
        return settings, True
    check = valid_hotkey or _default_hotkey_check
    rules: dict[str, Callable] = {
        "speed": lambda v: _number(v) and MIN_SPEED <= v <= MAX_SPEED,
        "idle_minutes": lambda v: _number(v) and v >= 0,
        "chatterbox_idle_minutes": lambda v: _number(v) and v >= 0,
        "engine": lambda v: v in ENGINES,
        "voice": _text,
        "english_voice": lambda v: isinstance(v, str),  # "" is a choice: English reading off
        "language": _text,
        "hotkey": lambda v: _text(v) and check(v),
        "pronunciation_hotkey": lambda v: _text(v) and check(v),
        "pause_hotkey": lambda v: _text(v) and check(v),
        "copy_chord": lambda v: v in COPY_CHORDS,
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


def _write(path: Path, data: dict) -> None:
    """Writes beside the file and then replaces it, so the file is never seen half written."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(temporary, path)


def _everything(settings: Settings) -> dict:
    return {f.name: getattr(settings, f.name) for f in fields(Settings)}


def save_settings(path: Path, settings: Settings) -> None:
    """Writes every setting, replacing whatever the file held."""
    _write(path, _everything(settings))


def write_defaults(path: Path) -> None:
    """At the first start: the file with every default value, so the person finds every key where the notices send
    them. A file that is there, readable or not, is never touched."""
    if not path.exists():
        save_settings(path, Settings())


def save_setting(path: Path, settings: Settings, name: str) -> None:
    """Saves the one setting `name` the tray changed: the file is read again and only that key is replaced, so a hand
    edit made since the start is kept. Without a file, every setting is written. A file that cannot be read is the
    person's edit in progress and is left alone: ValueError."""
    try:
        data = _read(path)
    except FileNotFoundError:
        save_settings(path, settings)
        return
    except ValueError as error:
        raise ValueError(f"{path} could not be read, so it was not saved over") from error
    if not isinstance(data, dict):
        raise ValueError(f"{path} does not hold an object, so it was not saved over")
    data[name] = getattr(settings, name)
    _write(path, data)

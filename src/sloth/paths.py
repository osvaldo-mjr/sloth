"""Where the program keeps its settings, its files, its logs, its model files and the second voice, the folders created
on demand, and the name that tells a copy with other folders from the usual one.

Two environment variables are a way to run a second copy with its own folder: `SLOTH_PROFILE` is one folder in place of
both usual ones, and `SLOTH_PRONUNCIATIONS` a pronunciations file in place of the folder's own.
"""
import os
import zlib
from pathlib import Path


def _profile() -> Path | None:
    folder = os.environ.get("SLOTH_PROFILE")
    return Path(folder) if folder else None


def instance_name() -> str:
    """The name `win.instance` lets one copy hold. A copy with a profile has its folder's, so it runs beside the usual
    copy and not beside another of the same profile."""
    profile = _profile()
    if profile is None:
        return "Local\\Sloth"
    folder = os.path.normcase(os.path.abspath(profile))
    return f"Local\\Sloth-{zlib.crc32(folder.encode('utf-8')):08x}"


def config_dir() -> Path:
    folder = _profile() or Path(os.environ["APPDATA"]) / "Sloth"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _local_dir() -> Path:
    folder = _profile() or Path(os.environ["LOCALAPPDATA"]) / "Sloth"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def models_dir() -> Path:
    folder = _local_dir() / "models"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def chatterbox_program_dir() -> Path:
    """The second voice's own program, with its environment: in the project's folder, from which Sloth runs."""
    return Path(__file__).resolve().parents[2] / "voices" / "chatterbox"


def launcher() -> Path:
    """Sloth.exe, which the installer compiles into the project's folder: what Windows is told to open, so that it
    shows Sloth's name and icon and not Python's. Not there when the installer found no compiler, or in a checkout
    that was never installed."""
    return Path(__file__).resolve().parents[2] / "Sloth.exe"


def chatterbox_weights_dir() -> Path:
    """The second voice's weights and its reference clip. Not created here: without the voice there is no folder."""
    return models_dir() / "chatterbox"


def log_file() -> Path:
    """sloth.log, with sloth.log.1 and sloth.log.2 beside it once it has rotated. It never holds the text read."""
    return _local_dir() / "sloth.log"


def voice_worker_log() -> Path:
    """What the second voice's process writes to its stderr."""
    return _local_dir() / "voice-worker.log"


def config_file() -> Path:
    return config_dir() / "config.json"


def pronunciations_file() -> Path:
    chosen = os.environ.get("SLOTH_PRONUNCIATIONS")
    return Path(chosen) if chosen else config_dir() / "pronuncias.txt"


def last_reading_file() -> Path:
    return config_dir() / "ultima-leitura.txt"

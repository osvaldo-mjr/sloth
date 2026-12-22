"""Where the program keeps its settings, its files, its log and its model files, the folders created on demand."""
import os
from pathlib import Path


def config_dir() -> Path:
    folder = Path(os.environ["APPDATA"]) / "Sloth"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _local_dir() -> Path:
    folder = Path(os.environ["LOCALAPPDATA"]) / "Sloth"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def models_dir() -> Path:
    folder = _local_dir() / "models"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def log_file() -> Path:
    """sloth.log, with sloth.log.1 and sloth.log.2 beside it once it has rotated. It never holds the text read."""
    return _local_dir() / "sloth.log"


def config_file() -> Path:
    return config_dir() / "config.json"


def pronunciations_file() -> Path:
    return config_dir() / "pronuncias.txt"


def last_reading_file() -> Path:
    return config_dir() / "ultima-leitura.txt"

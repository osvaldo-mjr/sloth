"""Where the program keeps its settings, its files and its model files, created on demand."""
import os
from pathlib import Path


def config_dir() -> Path:
    folder = Path(os.environ["APPDATA"]) / "Sloth"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def models_dir() -> Path:
    folder = Path(os.environ["LOCALAPPDATA"]) / "Sloth" / "models"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def config_file() -> Path:
    return config_dir() / "config.json"


def pronunciations_file() -> Path:
    return config_dir() / "pronuncias.txt"


def last_reading_file() -> Path:
    return config_dir() / "ultima-leitura.txt"

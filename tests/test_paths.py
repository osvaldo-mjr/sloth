"""The folders the program keeps things in, checked against a fake environment."""
from pathlib import Path

import pytest

from sloth import paths


@pytest.fixture(autouse=True)
def no_profile(monkeypatch):
    for name in ("SLOTH_PROFILE", "SLOTH_PRONUNCIATIONS"):
        monkeypatch.delenv(name, raising=False)


def test_folders_follow_the_environment_and_are_created(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    assert paths.config_dir() == tmp_path / "roaming" / "Sloth"
    assert paths.config_dir().is_dir()
    assert paths.models_dir() == tmp_path / "local" / "Sloth" / "models"
    assert paths.models_dir().is_dir()


def test_file_paths_sit_in_the_config_folder_and_are_not_created(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    base = tmp_path / "Sloth"
    assert paths.config_file() == base / "config.json"
    assert paths.pronunciations_file() == base / "pronuncias.txt"
    assert paths.last_reading_file() == base / "ultima-leitura.txt"
    assert not paths.config_file().exists()


def test_a_profile_folder_takes_the_place_of_both_folders_and_is_created(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    profile = tmp_path / "second" / "profile"
    monkeypatch.setenv("SLOTH_PROFILE", str(profile))
    assert paths.config_dir() == profile and profile.is_dir()
    assert paths.config_file() == profile / "config.json"
    assert paths.pronunciations_file() == profile / "pronuncias.txt"
    assert paths.log_file() == profile / "sloth.log"
    assert paths.models_dir() == profile / "models"
    assert not (tmp_path / "roaming").exists() and not (tmp_path / "local").exists()


def test_an_empty_variable_is_no_profile_and_no_pronunciations_file(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setenv("SLOTH_PROFILE", "")
    monkeypatch.setenv("SLOTH_PRONUNCIATIONS", "")
    assert paths.pronunciations_file() == tmp_path / "Sloth" / "pronuncias.txt"
    assert paths.instance_name() == "Local\\Sloth"


def test_the_pronunciations_file_can_be_another_with_or_without_a_profile(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setenv("SLOTH_PRONUNCIATIONS", str(tmp_path / "mine.txt"))
    assert paths.pronunciations_file() == tmp_path / "mine.txt"
    monkeypatch.setenv("SLOTH_PROFILE", str(tmp_path / "profile"))
    assert paths.pronunciations_file() == tmp_path / "mine.txt"
    assert not (tmp_path / "mine.txt").exists()


def test_the_voice_workers_log_sits_beside_the_programs(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert paths.voice_worker_log() == tmp_path / "Sloth" / "voice-worker.log"


def test_the_second_voice_has_its_program_in_the_project_and_its_weights_beside_the_models(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    project = Path(__file__).resolve().parents[1]
    assert paths.chatterbox_program_dir() == project / "voices" / "chatterbox"
    assert paths.chatterbox_weights_dir() == paths.models_dir() / "chatterbox"
    assert not paths.chatterbox_weights_dir().exists()  # made by the download, not by asking where it is


def test_a_copy_with_a_profile_goes_by_a_name_of_its_own_the_same_at_every_start(tmp_path, monkeypatch):
    monkeypatch.delenv("SLOTH_PROFILE", raising=False)
    assert paths.instance_name() == "Local\\Sloth"
    names = []
    for folder in ("One", "one", "two"):
        monkeypatch.setenv("SLOTH_PROFILE", str(tmp_path / folder))
        names.append(paths.instance_name())
    assert names[0] == names[1] != names[2]  # Windows takes `One` and `one` for the same folder
    assert all(name.startswith("Local\\Sloth-") and name.count("\\") == 1 for name in names)


def test_the_launcher_sits_at_the_top_of_the_projects_folder():
    assert paths.launcher() == Path(paths.__file__).resolve().parents[2] / "Sloth.exe"

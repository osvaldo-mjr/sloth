"""The folders the program keeps things in, checked against a fake environment."""
from sloth import paths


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

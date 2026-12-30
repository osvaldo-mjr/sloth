"""Start with Windows: the command string and the on/off logic, with the registry faked."""
import sys
from pathlib import Path

from sloth.win import startup


class FakeRegistry:
    def __init__(self):
        self.value = None

    def read(self):
        return self.value

    def write(self, command):
        self.value = command

    def delete(self):
        self.value = None


def fake(monkeypatch):
    reg = FakeRegistry()
    monkeypatch.setattr(startup, "_read_value", reg.read)
    monkeypatch.setattr(startup, "_write_value", reg.write)
    monkeypatch.setattr(startup, "_delete_value", reg.delete)
    return reg


def test_without_the_launcher_the_command_quotes_pythonw_beside_the_interpreter(tmp_path, monkeypatch):
    monkeypatch.setattr(startup.paths, "launcher", lambda: tmp_path / "Sloth.exe")
    expected = f'"{Path(sys.executable).with_name("pythonw.exe")}" -m sloth'
    assert startup.command() == expected


def test_with_the_launcher_the_command_is_the_launcher_alone_so_windows_lists_sloth(tmp_path, monkeypatch):
    launcher = tmp_path / "Sloth.exe"
    launcher.write_bytes(b"")
    monkeypatch.setattr(startup.paths, "launcher", lambda: launcher)
    assert startup.command() == f'"{launcher}"'


def test_on_and_off(monkeypatch):
    reg = fake(monkeypatch)
    assert startup.enabled() is False
    startup.set_enabled(False)  # no-op on a missing value
    startup.set_enabled(True)
    assert reg.value == startup.command() and startup.enabled() is True
    startup.set_enabled(False)
    assert reg.value is None and startup.enabled() is False

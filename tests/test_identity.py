"""The name Windows puts on Sloth's notices: what the installer writes, with the registry faked, and what the process
tells Windows it is, asked back from Windows itself."""
import ctypes
from ctypes import wintypes
from pathlib import Path

from sloth.icon import icon_file
from sloth.win import identity


def fake(monkeypatch):
    store = {}
    monkeypatch.setattr(identity, "_write", lambda values: store.update(values))
    monkeypatch.setattr(identity, "_delete", store.clear)
    return store


def test_registering_names_the_application_and_points_at_its_picture(monkeypatch):
    store = fake(monkeypatch)
    identity.register()
    assert store == {"DisplayName": "Sloth", "IconUri": str(icon_file(256))}
    assert Path(store["IconUri"]).is_file()


def test_unregistering_takes_it_all_away_and_twice_is_no_error(monkeypatch):
    store = fake(monkeypatch)
    identity.register()
    identity.unregister()
    identity.unregister()
    assert store == {}


def test_the_key_is_the_one_windows_reads_for_this_identity():
    assert identity.APP_ID == "Sloth.Reader"
    assert identity.KEY == r"Software\Classes\AppUserModelId\Sloth.Reader"


def test_the_process_says_it_is_sloth_and_windows_says_it_back():
    assert identity.adopt() is True
    shell32 = ctypes.WinDLL("shell32")
    shell32.GetCurrentProcessExplicitAppUserModelID.argtypes = [ctypes.POINTER(wintypes.LPWSTR)]
    shell32.GetCurrentProcessExplicitAppUserModelID.restype = ctypes.c_long
    told = wintypes.LPWSTR()
    assert shell32.GetCurrentProcessExplicitAppUserModelID(ctypes.byref(told)) == 0
    try:
        assert told.value == identity.APP_ID
    finally:
        ctypes.windll.ole32.CoTaskMemFree(told)

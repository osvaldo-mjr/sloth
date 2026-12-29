"""The model files: what is missing, and downloading them with a fake opener."""
import hashlib
import http.client
from pathlib import Path

import pytest

from sloth import models, texts
from sloth.models import ChecksumMismatch, ModelFile


class FakeResponse:
    def __init__(self, data):
        self.data, self.pos = data, 0

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self, n=-1):
        chunk = self.data[self.pos:] if n < 0 else self.data[self.pos:self.pos + n]
        self.pos += len(chunk)
        return chunk


def make(monkeypatch, payloads):
    files = tuple(ModelFile(name, f"http://x/{name}", hashlib.sha256(d).hexdigest(), len(d))
                  for name, d in payloads.items())
    monkeypatch.setattr(models, "MODEL_FILES", files)
    return files


def test_real_table_has_the_two_files():
    names = {m.name: m for m in models.MODEL_FILES}
    assert names["kokoro-v1.0.onnx"].size == 325532387
    assert names["voices-v1.0.bin"].size == 28214398
    assert names["kokoro-v1.0.onnx"].url.startswith(
        "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/")


HF = "https://huggingface.co/ResembleAI/chatterbox/resolve/5bb1f6ee58e50c3b8d408bc82a6d3740c2db6e18/"


def test_the_second_voices_table_has_its_seven_files():
    assert [(m.name, m.url, m.size, m.sha256) for m in models.CHATTERBOX_FILES] == [
        ("ve.pt", HF + "ve.pt", 5698626, "4b16d836bc598509860f6fa068165a8bb5e9ac84f05582dfcf278a5a372879f1"),
        ("t3_mtl23ls_v3.safetensors", HF + "t3_mtl23ls_v3.safetensors", 2143989928,
         "5abca8321ede76f8e61f1cc0d19aea6c946b28871017ce8726f8a69203f05953"),
        ("s3gen.pt", HF + "s3gen.pt", 1057165844, "9b9ff07e60b20c136e2b1b3d7563a24604e8d2c4c267888d1ee929dd0151d2a3"),
        ("grapheme_mtl_merged_expanded_v1.json", HF + "grapheme_mtl_merged_expanded_v1.json", 69989,
         "69632f47220a788a52ce2661d096453c5655e9bf25289d89a8d832c46ee07dbf"),
        ("conds.pt", HF + "conds.pt", 107374, "6552d70568833628ba019c6b03459e77fe71ca197d5c560cef9411bee9d87f4e"),
        ("Cangjie5_TC.json", HF + "Cangjie5_TC.json", 1920163,
         "7073fd9de919443ae88e0bd2449917a65fe54898a4413ed1edcc4b67f28bce8c"),
        ("reference.flac", "https://storage.googleapis.com/chatterbox-demo-samples/mtl_prompts/pt_m1.flac", 328191,
         "62dca8aa7adcdc3bfa8fc0962ba58407f9f18fab42d5d3b12e0af2b176aff925")]


def test_missing_lists_absent_and_wrong_size_only(tmp_path, monkeypatch):
    a, b = make(monkeypatch, {"a.bin": b"aaaa", "b.bin": b"bbbbbb"})
    assert models.missing(tmp_path) == [a, b]
    (tmp_path / "a.bin").write_bytes(b"aaaa")
    (tmp_path / "b.bin").write_bytes(b"short")
    assert models.missing(tmp_path) == [b]
    (tmp_path / "b.bin").write_bytes(b"bbbbbb")
    assert models.missing(tmp_path) == []


def test_good_download_is_renamed_into_place(tmp_path, monkeypatch):
    monkeypatch.setenv("SLOTH_LANG", "pt")
    make(monkeypatch, {"a.bin": b"x" * 100})
    lines = []
    models.fetch(tmp_path, report=lines.append, opener=lambda url, timeout: FakeResponse(b"x" * 100))
    assert (tmp_path / "a.bin").read_bytes() == b"x" * 100
    assert [p.name for p in tmp_path.iterdir()] == ["a.bin"]
    assert lines[0].startswith("Baixando a.bin") and lines[-1] == texts.MODELS_CHECKED


def test_the_download_gives_up_on_a_stalled_connection(tmp_path, monkeypatch):
    make(monkeypatch, {"a.bin": b"x"})
    timeouts = []

    def opener(url, timeout):
        timeouts.append(timeout)
        return FakeResponse(b"x")

    models.fetch(tmp_path, report=lambda s: None, opener=opener)
    assert timeouts == [30]


def test_wrong_checksum_leaves_no_file_and_raises(tmp_path, monkeypatch):
    make(monkeypatch, {"a.bin": b"x" * 100})
    with pytest.raises(ChecksumMismatch) as err:
        models.fetch(tmp_path, report=lambda s: None, opener=lambda url, timeout: FakeResponse(b"y" * 100))
    assert "a.bin" in str(err.value) and str(err.value) == texts.MODELS_MISMATCH.format(name="a.bin")
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("failure", [http.client.IncompleteRead(b"x"), TimeoutError("timed out"), OSError("refused"),
                                     ChecksumMismatch("a.bin")])
def test_a_failed_download_is_one_line_and_exit_code_1(monkeypatch, failure):
    def fetch(directory, files):
        raise failure

    lines = []
    monkeypatch.setattr(models, "fetch", fetch)
    assert models.main(folder=lambda: None, report=lines.append) == 1
    assert len(lines) == 1 and "\n" not in lines[0]


def test_a_download_that_works_is_exit_code_0(monkeypatch):
    monkeypatch.setattr(models, "fetch", lambda directory, files: None)
    assert models.main(folder=lambda: None, report=lambda s: None) == 0


def test_the_argument_chooses_the_files_and_their_folder(tmp_path, monkeypatch):
    monkeypatch.delenv("SLOTH_PROFILE", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    fetched = []
    monkeypatch.setattr(models, "fetch", lambda directory, files: fetched.append((directory, files)))
    assert models.main() == 0 and models.main(["chatterbox"]) == 0
    folder = tmp_path / "Sloth" / "models"
    assert fetched == [(folder, models.MODEL_FILES), (folder / "chatterbox", models.CHATTERBOX_FILES)]


@pytest.mark.parametrize("arguments", [["piper"], ["chatterbox", "again"], [""]])
def test_an_argument_it_does_not_know_is_one_line_and_exit_code_1(monkeypatch, arguments):
    monkeypatch.setattr(models, "fetch", lambda *args: pytest.fail("must not download"))
    lines = []
    assert models.main(arguments, report=lines.append) == 1
    assert lines == [texts.MODELS_UNKNOWN.format(name=" ".join(arguments))] and "\n" not in lines[0]


def test_another_set_of_files_is_downloaded_by_the_same_rules(tmp_path):
    good = ModelFile("ve.pt", "http://x/ve.pt", hashlib.sha256(b"weights").hexdigest(), 7)
    there = ModelFile("conds.pt", "http://x/conds.pt", "not looked at", 4)
    folder, asked = tmp_path / "chatterbox", []
    folder.mkdir()
    (folder / "conds.pt").write_bytes(b"1234")

    def opener(url, timeout):
        asked.append(url)
        return FakeResponse(b"weights")

    models.fetch(folder, (good, there), report=lambda s: None, opener=opener)
    assert asked == ["http://x/ve.pt"] and (folder / "ve.pt").read_bytes() == b"weights"


def test_the_voice_files_are_found_by_their_kind():
    model, voices = models.voice_files(Path("C:/m"))
    assert model == Path("C:/m/kokoro-v1.0.onnx") and voices == Path("C:/m/voices-v1.0.bin")


def test_the_download_speaks_english_when_the_language_is_english(tmp_path, monkeypatch):
    monkeypatch.setenv("SLOTH_LANG", "en")
    make(monkeypatch, {"a.bin": b"x" * 100})
    lines = []
    models.fetch(tmp_path, report=lines.append, opener=lambda url, timeout: FakeResponse(b"x" * 100))
    assert lines == ["Downloading a.bin (0 MB)...", "Checked."]
    with pytest.raises(ChecksumMismatch) as err:
        models.fetch(tmp_path / "other", report=lambda s: None, opener=lambda url, timeout: FakeResponse(b"y" * 100))
    assert str(err.value) == "The file a.bin did not arrive as expected and was discarded."


def test_nothing_missing_downloads_nothing(tmp_path, monkeypatch):
    monkeypatch.setenv("SLOTH_LANG", "pt")
    make(monkeypatch, {"a.bin": b"x"})
    (tmp_path / "a.bin").write_bytes(b"x")
    lines = []

    def boom(url):
        raise AssertionError("must not download")

    models.fetch(tmp_path, report=lines.append, opener=boom)
    assert lines == [texts.MODELS_IN_PLACE] and texts.MODELS_IN_PLACE == "Os arquivos do modelo já estão no lugar."

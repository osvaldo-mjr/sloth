"""The model files: what is missing, and downloading them with a fake opener."""
import hashlib

import pytest

from sloth import models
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


def test_missing_lists_absent_and_wrong_size_only(tmp_path, monkeypatch):
    a, b = make(monkeypatch, {"a.bin": b"aaaa", "b.bin": b"bbbbbb"})
    assert models.missing(tmp_path) == [a, b]
    (tmp_path / "a.bin").write_bytes(b"aaaa")
    (tmp_path / "b.bin").write_bytes(b"short")
    assert models.missing(tmp_path) == [b]
    (tmp_path / "b.bin").write_bytes(b"bbbbbb")
    assert models.missing(tmp_path) == []


def test_good_download_is_renamed_into_place(tmp_path, monkeypatch):
    make(monkeypatch, {"a.bin": b"x" * 100})
    lines = []
    models.fetch(tmp_path, report=lines.append, opener=lambda url: FakeResponse(b"x" * 100))
    assert (tmp_path / "a.bin").read_bytes() == b"x" * 100
    assert [p.name for p in tmp_path.iterdir()] == ["a.bin"]
    assert lines[0].startswith("Baixando a.bin") and lines[-1] == "Conferido."


def test_wrong_checksum_leaves_no_file_and_raises(tmp_path, monkeypatch):
    make(monkeypatch, {"a.bin": b"x" * 100})
    with pytest.raises(ChecksumMismatch) as err:
        models.fetch(tmp_path, report=lambda s: None, opener=lambda url: FakeResponse(b"y" * 100))
    assert "a.bin" in str(err.value)
    assert list(tmp_path.iterdir()) == []


def test_nothing_missing_downloads_nothing(tmp_path, monkeypatch):
    make(monkeypatch, {"a.bin": b"x"})
    (tmp_path / "a.bin").write_bytes(b"x")
    lines = []

    def boom(url):
        raise AssertionError("must not download")

    models.fetch(tmp_path, report=lines.append, opener=boom)
    assert lines == ["Os arquivos do modelo já estão no lugar."]

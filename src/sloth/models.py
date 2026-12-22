"""The voice's two model files: where they are, noticing which are missing, and downloading them, checked by sha256."""
import hashlib
import http.client
import sys
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from sloth import texts

_BASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
_CHUNK = 1024 * 1024
_TIMEOUT = 30  # seconds a stalled connection is waited for, at the start and between two chunks


@dataclass(frozen=True)
class ModelFile:
    name: str
    url: str
    sha256: str
    size: int


MODEL_FILES: tuple[ModelFile, ...] = (
    ModelFile("kokoro-v1.0.onnx", _BASE + "kokoro-v1.0.onnx",
              "7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5", 325532387),
    ModelFile("voices-v1.0.bin", _BASE + "voices-v1.0.bin",
              "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d", 28214398),
)


class ChecksumMismatch(RuntimeError):
    def __init__(self, name: str) -> None:
        super().__init__(texts.MODELS_MISMATCH.format(name=name))
        self.name = name


def voice_files(directory: Path) -> tuple[Path, Path]:
    """The model and the voices, in `directory`."""
    model = next(directory / f.name for f in MODEL_FILES if f.name.endswith(".onnx"))
    voices = next(directory / f.name for f in MODEL_FILES if f.name.endswith(".bin"))
    return model, voices


def missing(directory: Path) -> list[ModelFile]:
    """The files that are absent or whose size differs; nothing is hashed."""
    result = []
    for model in MODEL_FILES:
        target = directory / model.name
        if not target.is_file() or target.stat().st_size != model.size:
            result.append(model)
    return result


def fetch(directory: Path, report: Callable[[str], None] = print,
          opener=urllib.request.urlopen) -> None:
    todo = missing(directory)
    if not todo:
        report(texts.MODELS_IN_PLACE)
        return
    directory.mkdir(parents=True, exist_ok=True)
    for model in todo:
        report(texts.MODELS_DOWNLOADING.format(name=model.name, megabytes=round(model.size / 1_000_000)))
        part = directory / (model.name + ".part")
        digest = hashlib.sha256()
        try:
            with opener(model.url, timeout=_TIMEOUT) as response, open(part, "wb") as out:
                while chunk := response.read(_CHUNK):
                    digest.update(chunk)
                    out.write(chunk)
        except BaseException:
            part.unlink(missing_ok=True)
            raise
        if digest.hexdigest() != model.sha256:
            part.unlink(missing_ok=True)
            raise ChecksumMismatch(model.name)
        part.replace(directory / model.name)
    report(texts.MODELS_CHECKED)


def main(folder: Callable[[], Path] | None = None, report: Callable[[str], None] = print) -> int:
    """Downloads what is missing into the models folder: 0, or 1 with one line saying why it failed."""
    if folder is None:
        from sloth.paths import models_dir as folder
    try:
        fetch(folder())
    except (ChecksumMismatch, OSError, http.client.HTTPException) as error:
        # A timeout is an OSError; a connection cut mid-file is an HTTPException (IncompleteRead), not an OSError.
        report(" ".join(str(error).split()) or type(error).__name__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

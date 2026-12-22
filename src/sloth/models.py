"""The voice's two model files: noticing which are missing and downloading them, checked by sha256."""
import hashlib
import sys
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

_BASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
_CHUNK = 1024 * 1024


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
        super().__init__(f"O arquivo {name} chegou diferente do esperado e foi descartado.")
        self.name = name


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
        report("Os arquivos do modelo já estão no lugar.")
        return
    directory.mkdir(parents=True, exist_ok=True)
    for model in todo:
        report(f"Baixando {model.name} ({round(model.size / 1_000_000)} MB)…")
        part = directory / (model.name + ".part")
        digest = hashlib.sha256()
        try:
            with opener(model.url) as response, open(part, "wb") as out:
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
    report("Conferido.")


if __name__ == "__main__":
    from sloth.paths import models_dir

    try:
        fetch(models_dir())
    except (ChecksumMismatch, OSError) as error:
        print(error)
        sys.exit(1)

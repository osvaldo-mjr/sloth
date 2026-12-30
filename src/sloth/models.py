"""The files of each voice: which they are, noticing which are missing, and downloading them, checked by sha256.

`python -m sloth.models` downloads Kokoro's two; `python -m sloth.models chatterbox` those of the second voice."""
import hashlib
import http.client
import sys
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from sloth import texts

_BASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
_CHATTERBOX = "https://huggingface.co/ResembleAI/chatterbox/resolve/5bb1f6ee58e50c3b8d408bc82a6d3740c2db6e18/"
_CHUNK = 1024 * 1024
_TIMEOUT = 30  # seconds a stalled connection is waited for, at the start and between two chunks


@dataclass(frozen=True)
class ModelFile:
    name: str
    url: str
    sha256: str
    size: int


MODEL_FILES: tuple[ModelFile, ...] = (  # Kokoro's
    ModelFile("kokoro-v1.0.onnx", _BASE + "kokoro-v1.0.onnx",
              "7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5", 325532387),
    ModelFile("voices-v1.0.bin", _BASE + "voices-v1.0.bin",
              "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d", 28214398),
)

# The sizes and hashes are of the files the second voice was measured with on 2026-12-29.
CHATTERBOX_FILES: tuple[ModelFile, ...] = (
    ModelFile("ve.pt", _CHATTERBOX + "ve.pt",
              "4b16d836bc598509860f6fa068165a8bb5e9ac84f05582dfcf278a5a372879f1", 5698626),
    ModelFile("t3_mtl23ls_v3.safetensors", _CHATTERBOX + "t3_mtl23ls_v3.safetensors",
              "5abca8321ede76f8e61f1cc0d19aea6c946b28871017ce8726f8a69203f05953", 2143989928),
    ModelFile("s3gen.pt", _CHATTERBOX + "s3gen.pt",
              "9b9ff07e60b20c136e2b1b3d7563a24604e8d2c4c267888d1ee929dd0151d2a3", 1057165844),
    ModelFile("grapheme_mtl_merged_expanded_v1.json", _CHATTERBOX + "grapheme_mtl_merged_expanded_v1.json",
              "69632f47220a788a52ce2661d096453c5655e9bf25289d89a8d832c46ee07dbf", 69989),
    ModelFile("conds.pt", _CHATTERBOX + "conds.pt",
              "6552d70568833628ba019c6b03459e77fe71ca197d5c560cef9411bee9d87f4e", 107374),
    ModelFile("Cangjie5_TC.json", _CHATTERBOX + "Cangjie5_TC.json",
              "7073fd9de919443ae88e0bd2449917a65fe54898a4413ed1edcc4b67f28bce8c", 1920163),
    # The voice it speaks with: a clip of the model's authors' public demo, fetched from their address.
    ModelFile("reference.flac", "https://storage.googleapis.com/chatterbox-demo-samples/mtl_prompts/pt_m1.flac",
              "62dca8aa7adcdc3bfa8fc0962ba58407f9f18fab42d5d3b12e0af2b176aff925", 328191),
)


class ChecksumMismatch(RuntimeError):
    def __init__(self, name: str) -> None:
        super().__init__(texts.MODELS_MISMATCH.format(name=name))
        self.name = name


def voice_files(directory: Path) -> tuple[Path, Path]:
    """Kokoro's model and voices, in `directory`."""
    model = next(directory / f.name for f in MODEL_FILES if f.name.endswith(".onnx"))
    voices = next(directory / f.name for f in MODEL_FILES if f.name.endswith(".bin"))
    return model, voices


def missing(directory: Path, files: Sequence[ModelFile] | None = None) -> list[ModelFile]:
    """The ones of `files`, Kokoro's when not given, that are absent or whose size differs; nothing is hashed."""
    result = []
    for model in MODEL_FILES if files is None else files:
        target = directory / model.name
        if not target.is_file() or target.stat().st_size != model.size:
            result.append(model)
    return result


def fetch(directory: Path, files: Sequence[ModelFile] | None = None, report: Callable[[str], None] = print,
          opener=urllib.request.urlopen) -> None:
    todo = missing(directory, files)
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


def main(arguments: Sequence[str] = (), folder: Callable[[], Path] | None = None,
         report: Callable[[str], None] = print) -> int:
    """Downloads what is missing of the voice the arguments name into its folder: 0, or 1 with one line saying why it
    failed."""
    from sloth import paths

    if not arguments:
        files, usual = MODEL_FILES, paths.models_dir
    elif list(arguments) == ["chatterbox"]:
        files, usual = CHATTERBOX_FILES, paths.chatterbox_weights_dir
    else:
        report(texts.MODELS_UNKNOWN.format(name=" ".join(arguments)))
        return 1
    try:
        fetch((folder or usual)(), files)
    except (ChecksumMismatch, OSError, http.client.HTTPException) as error:
        # A timeout is an OSError; a connection cut mid-file is an HTTPException (IncompleteRead), not an OSError.
        report(" ".join(str(error).split()) or type(error).__name__)
        return 1
    return 0


if __name__ == "__main__":
    from sloth.win import console

    console.write_as_the_console_reads()  # the installer shows these lines, read from a pipe
    sys.exit(main(sys.argv[1:]))

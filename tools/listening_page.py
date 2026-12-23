"""Makes the page the owner listens to on his phone: short clips side by side, to choose the silences and the way RAM is written by ear.

Run `uv run python tools/listening_page.py --out out/ouvir`; it writes `index.html` and the WAV files it points at into that folder.
"""

from __future__ import annotations

import argparse
import html
import sys
import wave
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np

from sloth.paths import models_dir
from sloth.speech import prepare
from sloth.speech.pronounce import builtin_pronunciations
from sloth.speech.segments import Pause, Segment
from sloth.voice.engine import SAMPLE_RATE, KokoroEngine

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tests"))
from casefile import load_case  # noqa: E402

SPEED = 1.3
VOICE, LANGUAGE = "pf_dora", "pt-br"  # every clip on the page is Portuguese
CASE = Path(__file__).resolve().parent.parent / "tests" / "cases" / "navegador-resposta.txt"
LAST_SPOKEN_OF_THE_STRETCH = "2. Abra o novo"  # the stretch runs from the heading through the numbered list

# The starting silences, in milliseconds.
START_PAUSES = {
    Pause.CLAUSE: 120, Pause.SENTENCE: 250, Pause.LINE: 350, Pause.ITEM: 350,
    Pause.CELL: 200, Pause.PARAGRAPH: 600, Pause.HEADING: 800, Pause.END: 0,
}

# A set names only line/item, paragraph and heading; every other pause keeps its starting value.
PAUSE_SETS = {
    "curtas": (250, 450, 600),
    "de início": (350, 600, 800),
    "longas": (500, 800, 1100),
}
SET_FILES = {"curtas": "2-curtas.wav", "de início": "2-de-inicio.wav", "longas": "2-longas.wav"}

# The plain text of the same stretch as the copy gave it (the lines of the case's html, emoji included), joined with
# single spaces: what the reader he uses today speaks, as one piece.
OLD_WAY_TEXT = " ".join([
    "Como configurar o leitor",
    "Feito ✅ O leitor usa 1,7 GB de memória RAM da placa e o comando npm run lan continua igual. Faça três coisas:",
    "Abra o arquivo de configuração",
    "Troque a velocidade:",
    "1,2 para textos longos",
    "1,5 para revisar",
    "Salve e aperte o atalho 🎉",
    "Depois, nesta ordem:",
    "Feche o programa antigo",
    "Abra o novo",
])

RAM_SENTENCE = "O leitor usa 1,7 GB de memória RAM da placa."
RAM_WRITINGS = [("RAM", "3-ram-maiuscula.wav"), ("ram", "3-ram-minuscula.wav"), ("rame", "3-rame.wav"), ("rã", "3-ra.wav")]

PAUSE_NAMES_PT = {
    Pause.CLAUSE: "pausa curta", Pause.SENTENCE: "fim de frase", Pause.LINE: "linha", Pause.ITEM: "item",
    Pause.CELL: "célula", Pause.PARAGRAPH: "parágrafo", Pause.HEADING: "título", Pause.END: "fim",
}


@dataclass
class Clip:
    file: str
    label: str
    listen_for: str
    seconds: float
    spoken: str | None = None  # the exact words, shown folded away under the clip


def pauses_for(line_item: int, paragraph: int, heading: int) -> dict[Pause, int]:
    pauses = dict(START_PAUSES)
    pauses[Pause.LINE] = pauses[Pause.ITEM] = line_item
    pauses[Pause.PARAGRAPH] = paragraph
    pauses[Pause.HEADING] = heading
    return pauses


def stretch_segments() -> list[Segment]:
    """The prepared segments of case 1, from the heading through `2. Abra o novo`; the last one ends the clip."""
    case = load_case(CASE)
    segments = prepare(case.html, "", builtin_pronunciations(), english=False)
    texts = [segment.text for segment in segments]
    stretch = segments[: texts.index(LAST_SPOKEN_OF_THE_STRETCH) + 1]
    stretch[-1] = replace(stretch[-1], pause=Pause.END)
    return stretch


def render(engine: KokoroEngine, segments: list[Segment], pauses: dict[Pause, int]) -> np.ndarray:
    """Each segment's audio followed by its pause as silence: the sound the program would make."""
    parts = []
    for segment in segments:
        parts.append(engine.speak(segment.text, SPEED, VOICE, LANGUAGE))
        parts.append(np.zeros(round(SAMPLE_RATE * pauses[segment.pause] / 1000), dtype=np.float32))
    return np.concatenate(parts)


def write_wav(path: Path, samples: np.ndarray) -> float:
    pcm = (np.clip(samples, -1.0, 1.0) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(SAMPLE_RATE)
        wav.writeframes(pcm.tobytes())
    return len(pcm) / SAMPLE_RATE


def segments_listing(segments: list[Segment], pauses: dict[Pause, int]) -> str:
    return "\n".join(f"{s.text}   [{PAUSE_NAMES_PT[s.pause]}: {pauses[s.pause]} ms]" for s in segments)


def clip_html(clip: Clip) -> str:
    spoken = ""
    if clip.spoken is not None:
        spoken = f"<details><summary>Ver o texto lido</summary><pre>{html.escape(clip.spoken)}</pre></details>"
    return (
        f'<div class="clip"><h3>{html.escape(clip.label)}</h3><p>{html.escape(clip.listen_for)}</p>'
        f'<audio controls preload="none" src="{clip.file}"></audio>{spoken}</div>'
    )


def page(comparison_1: list[Clip], comparison_2: list[Clip], comparison_3: list[Clip]) -> str:
    numbers = "".join(
        f"<li><b>{name}</b>: linha e item {a} ms, parágrafo {b} ms, título {c} ms</li>"
        for name, (a, b, c) in PAUSE_SETS.items()
    )
    sections = [
        ("1. Como era e como fica", "O mesmo trecho: do jeito de hoje e do jeito do leitor novo.", comparison_1, ""),
        ("2. Pausas", "O mesmo trecho com três conjuntos de pausas. Ouça o respiro entre os itens e os títulos.",
         comparison_2, f"<ul>{numbers}</ul>"),
        ("3. RAM", f"A frase “{RAM_SENTENCE}” com quatro jeitos de escrever RAM.", comparison_3, ""),
    ]
    body = "".join(
        f"<section><h2>{html.escape(title)}</h2><p>{html.escape(intro)}</p>{''.join(clip_html(c) for c in clips)}{extra}</section>"
        for title, intro, clips, extra in sections
    )
    return f"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><title>Sloth: escuta</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<style>
:root {{ color-scheme: light dark; font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }}
body {{ max-width: 36rem; margin: 0 auto; padding: 1rem; line-height: 1.5; font-size: 1.1rem; }}
h1 {{ font-size: 1.6rem; }} h2 {{ font-size: 1.3rem; margin-top: 2rem; }} h3 {{ font-size: 1.1rem; margin: 0 0 .25rem; }}
.clip {{ border: 1px solid GrayText; border-radius: .75rem; padding: .9rem; margin: 1rem 0; }}
.clip p {{ margin: .25rem 0 .6rem; }}
audio {{ width: 100%; height: 3rem; }}
summary {{ padding: .6rem 0; cursor: pointer; }}
pre {{ white-space: pre-wrap; margin: 0; font: inherit; font-size: .95rem; }}
</style></head><body>
<h1>Sloth: escuta</h1>
<p>Toque em cada áudio e escute. Não precisa de mais nada.</p>
{body}
<p><b>Me diz qual conjunto de pausas e qual RAM, por exemplo: "pausas: de início, RAM: rame".</b></p>
</body></html>
"""


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Make the listening page and its audio files.")
    parser.add_argument("--out", type=Path, required=True, help="folder to write index.html and the WAV files into")
    out = parser.parse_args(argv[1:]).out
    out.mkdir(parents=True, exist_ok=True)

    segments = stretch_segments()
    engine = KokoroEngine(models_dir() / "kokoro-v1.0.onnx", models_dir() / "voices-v1.0.bin")
    durations: list[tuple[str, float]] = []

    def save(name: str, samples: np.ndarray) -> float:
        seconds = write_wav(out / name, samples)
        durations.append((name, seconds))
        return seconds

    try:
        engine.load()
        # 1. the old way: the plain text as one piece
        old = save("1-como-era.wav", engine.speak(OLD_WAY_TEXT, SPEED, VOICE, LANGUAGE))
        # 2. the three sets; "de início" has the starting pauses, so it is also how it will be (comparison 1)
        set_clips, set_seconds = {}, {}
        for name, numbers in PAUSE_SETS.items():
            pauses = pauses_for(*numbers)
            set_seconds[name] = save(SET_FILES[name], render(engine, segments, pauses))
            set_clips[name] = segments_listing(segments, pauses)
        start_samples = out / SET_FILES["de início"]
        (out / "1-como-fica.wav").write_bytes(start_samples.read_bytes())
        durations.append(("1-como-fica.wav", set_seconds["de início"]))
        # 3. RAM
        ram_clips = []
        for writing, file in RAM_WRITINGS:
            sentence = RAM_SENTENCE.replace("RAM", writing)
            ram_clips.append(Clip(file, f"RAM escrito “{writing}”", "Como a voz diz a sigla.", save(file, engine.speak(sentence, SPEED, VOICE, LANGUAGE))))
    finally:
        engine.unload()

    comparison_1 = [
        Clip("1-como-era.wav", "Como era", "Tudo emendado, sem pausas: o jeito de hoje.", old, OLD_WAY_TEXT),
        Clip("1-como-fica.wav", "Como fica", "Pausas entre título, itens e parágrafos.", set_seconds["de início"],
             set_clips["de início"]),
    ]
    comparison_2 = [
        Clip(SET_FILES[name], name.capitalize(), "Escute se o respiro entre os itens e os títulos está bom.",
             set_seconds[name], set_clips[name])
        for name in PAUSE_SETS
    ]
    (out / "index.html").write_text(page(comparison_1, comparison_2, ram_clips), encoding="utf-8")

    for name, seconds in durations:
        print(f"{name}: {seconds:.1f} s")
    print(f"page: {out / 'index.html'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

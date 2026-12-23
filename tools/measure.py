"""Measures the voice on one text file: load time, time to first audio, synthesis time against audio length, and video memory.

Each segment is said by the voice of its language, with the starting settings, as a reading would say it."""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

from sloth.config import Settings
from sloth.speech import prepare
from sloth.speech.pronounce import builtin_pronunciations
from sloth.voice.engine import SAMPLE_RATE, KokoroEngine
from sloth.voice.voices import voices_for


def used_memory_mib() -> str:
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader"], capture_output=True, text=True, check=True
        )
        return out.stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unavailable"


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: python tools/measure.py <text file>")
        return 2
    text = Path(argv[1]).read_text(encoding="utf-8")
    settings = Settings()
    segments = prepare(None, text, builtin_pronunciations(), english=bool(settings.english_voice))
    voices = voices_for(settings.voice, settings.language, settings.english_voice)
    models = Path(os.environ["LOCALAPPDATA"]) / "Sloth" / "models"
    engine = KokoroEngine(models / "kokoro-v1.0.onnx", models / "voices-v1.0.bin")

    print(f"segments: {len(segments)}")
    print(f"video memory before load: {used_memory_mib()}")
    began = time.perf_counter()
    engine.load()
    print(f"load: {time.perf_counter() - began:.2f} s")

    synthesis = 0.0
    audio_seconds = 0.0
    first_audio = None
    for segment in segments:
        began = time.perf_counter()
        voice = voices[segment.language]
        samples = engine.speak(segment.text, settings.speed, voice.name, voice.language)
        took = time.perf_counter() - began
        synthesis += took
        audio_seconds += len(samples) / SAMPLE_RATE
        if first_audio is None:
            first_audio = took
    print(f"first segment's audio: {first_audio:.2f} s")
    print(f"synthesis: {synthesis:.2f} s for {audio_seconds:.2f} s of audio ({audio_seconds / synthesis:.1f}x real time)")
    print(f"video memory after the reading: {used_memory_mib()}")
    engine.unload()
    time.sleep(1)
    print(f"video memory after unload: {used_memory_mib()}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

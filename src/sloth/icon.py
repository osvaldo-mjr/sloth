"""Sloth's icon: a sloth asleep on a wave of sound. The tray, the windows and the Start menu shortcut wear it.

It is drawn twice, in `data/icon`: `sloth.svg`, with the two paws hanging over the wave, for 48 pixels and above, and
`sloth-small.svg`, the head over five bars, for the sizes where the paws would be a smear. `tools/icon.py` makes from
them the PNG at each size Windows asks for and `sloth.ico`; here a size is answered with the file made for it.
"""

from __future__ import annotations

from importlib.resources import files
from pathlib import Path

SMALL = (16, 20, 24, 32, 40)  # made from sloth-small.svg
LARGE = (48, 64, 128, 256)  # made from sloth.svg


def icon_file(size: int) -> Path:
    """The PNG made at `size`, one of SMALL or LARGE, for what takes a path and not an image."""
    return Path(str(files("sloth").joinpath("data", "icon", f"sloth-{size}.png")))


def icon_image(size: int):
    """The icon `size` pixels wide: the file made at that size, or else the next larger one scaled down. Past the
    largest file, that one scaled up."""
    from PIL import Image

    sizes = SMALL + LARGE
    made = next((candidate for candidate in sizes if candidate >= size), sizes[-1])
    with Image.open(icon_file(made)) as file:
        image = file.convert("RGBA")
    return image if made == size else image.resize((size, size), Image.Resampling.LANCZOS)

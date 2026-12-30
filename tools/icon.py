"""Makes the icon's image files from its two drawings: the PNG at each size Windows asks for, and the `.ico` the Start menu shortcut wears.

The drawings are `src/sloth/data/icon/sloth.svg` (48 pixels and above) and `sloth-small.svg` (below that). Run
`uv run python tools/icon.py` after changing one of them: Chrome or Edge, whichever the machine has, draws each at 1024
pixels, and the files are written beside the drawings. Nothing here runs when Sloth does.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

from sloth.icon import LARGE, SMALL

ICON_DIR = Path(__file__).resolve().parent.parent / "src" / "sloth" / "data" / "icon"
DRAWN_AT = 1024  # pixels: each size is this one scaled down
BROWSERS = (
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
)


def browser() -> Path:
    for candidate in BROWSERS:
        if candidate.exists():
            return candidate
    sys.exit("Neither Chrome nor Edge was found; one of them is needed to draw the icon.")


def drawn(drawing: Path, scratch: Path) -> Image.Image:
    """The drawing at DRAWN_AT pixels on a clear background, as the browser draws it."""
    page = scratch / f"{drawing.stem}.html"
    page.write_text(
        '<!DOCTYPE html><html><head><meta charset="utf-8"><style>html,body{margin:0;background:transparent}'
        f"svg{{display:block;width:{DRAWN_AT}px;height:{DRAWN_AT}px}}</style></head><body>"
        f"{drawing.read_text(encoding='utf-8').split('?>', 1)[1]}</body></html>",
        encoding="utf-8",
    )
    shot = scratch / f"{drawing.stem}.png"
    subprocess.run(
        [str(browser()), "--headless=new", "--disable-gpu", "--hide-scrollbars", "--default-background-color=00000000",
         f"--user-data-dir={scratch / 'profile'}", f"--window-size={DRAWN_AT},{DRAWN_AT}", f"--screenshot={shot}",
         page.as_uri()],
        check=True, capture_output=True,
    )
    with Image.open(shot) as image:
        return image.convert("RGBA")


def main() -> None:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        scratch = Path(folder)
        small, large = drawn(ICON_DIR / "sloth-small.svg", scratch), drawn(ICON_DIR / "sloth.svg", scratch)
    images = {}
    for sizes, source in ((SMALL, small), (LARGE, large)):
        for size in sizes:
            images[size] = source.resize((size, size), Image.Resampling.LANCZOS)
            images[size].save(ICON_DIR / f"sloth-{size}.png", optimize=True)
    largest = max(images)
    images[largest].save(ICON_DIR / "sloth.ico", format="ICO", sizes=[(size, size) for size in images],
                         append_images=[image for size, image in images.items() if size != largest])
    print(f"Wrote {len(images)} PNG files and sloth.ico to {ICON_DIR}")


if __name__ == "__main__":
    main()

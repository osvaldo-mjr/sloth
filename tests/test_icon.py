"""The icon's image files and which of them each size is given, without a tray or a window."""

from importlib.resources import files

import pytest
from PIL import Image

from sloth.icon import LARGE, SMALL, icon_image


def made(size: int) -> Image.Image:
    return Image.open(files("sloth").joinpath("data", "icon", f"sloth-{size}.png")).convert("RGBA")


@pytest.mark.parametrize("size", SMALL + LARGE)
def test_a_size_that_has_a_file_is_that_file_as_it_is(size):
    image = icon_image(size)
    assert image.mode == "RGBA" and image.size == (size, size)
    assert image.tobytes() == made(size).tobytes()


def test_a_size_between_two_files_is_the_next_larger_one_scaled_down():
    image = icon_image(28)
    assert image.size == (28, 28)
    assert image.tobytes() == made(32).resize((28, 28), Image.Resampling.LANCZOS).tobytes()


def test_a_size_past_the_largest_file_is_the_largest_one_scaled_up():
    image = icon_image(300)
    assert image.size == (300, 300)
    assert image.tobytes() == made(256).resize((300, 300), Image.Resampling.LANCZOS).tobytes()


@pytest.mark.parametrize("size", SMALL + LARGE)
def test_the_tile_has_clear_corners_and_a_solid_middle(size):
    image = icon_image(size)
    assert image.getpixel((0, 0))[3] < 8 and image.getpixel((size - 1, size - 1))[3] < 8  # a scaled edge leaves a trace
    assert image.getpixel((size // 2, size // 2))[3] == 255


def test_the_small_drawing_ends_where_the_large_one_begins():
    assert max(SMALL) < min(LARGE) == 48
    assert sorted(SMALL + LARGE) == list(SMALL + LARGE)


def test_the_shortcuts_icon_file_holds_every_size_as_its_own_file_draws_it():
    with Image.open(files("sloth").joinpath("data", "icon", "sloth.ico")) as ico:
        assert ico.ico.sizes() == {(size, size) for size in SMALL + LARGE}
        for size in SMALL + LARGE:
            assert ico.ico.getimage((size, size)).convert("RGBA").tobytes() == made(size).tobytes()

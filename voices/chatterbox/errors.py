# SPDX-License-Identifier: GPL-3.0-only
"""The failures this program tells apart, and how one is recognised as the video card's."""

_CARD_TYPES = {"OutOfMemoryError", "AcceleratorError"}  # by name: PyTorch is not imported to ask this
_CARD_WORDS = ("cuda", "cudnn", "cublas", "cufft")


class NothingToSay(ValueError):
    """The text has no letter or digit, or the model made no speech for it."""


class NoCard(RuntimeError):
    """PyTorch finds no video card it can use."""


class NoSound(RuntimeError):
    """The voice answered with silence, or with samples that are not numbers."""


def is_card_failure(error: BaseException | None) -> bool:
    """Whether `error`, or one that caused it, says the card could not be used: there is none, its memory ran out, or
    a call to it failed. PyTorch gives that last kind no type of its own, only a RuntimeError whose message names the
    library that failed, so the message is read here. It is read and never repeated."""
    while error is not None:
        if isinstance(error, NoCard) or type(error).__name__ in _CARD_TYPES:
            return True
        if isinstance(error, RuntimeError) and any(word in str(error).lower() for word in _CARD_WORDS):
            return True
        error = error.__cause__ or error.__context__
    return False

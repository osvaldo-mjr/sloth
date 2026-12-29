# SPDX-License-Identifier: GPL-3.0-only
"""The two names `multilingual_graph.py` imports from its own application, reduced to what this program needs."""


class SpeechGenerationLimit(RuntimeError):
    """The token loop reached its limit without the model saying the speech had ended."""


def check_cancelled(event) -> None:
    """Their application stops a sentence here when asked to. This one is never asked: Sloth ends the process."""

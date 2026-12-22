"""Runs every case of the notebook in tests/cases: what a real copy should sound like, one test per file."""

from pathlib import Path

import pytest
from casefile import load_case, parse_spoken_line

from sloth.speech import prepare
from sloth.speech.pronounce import builtin_pronunciations
from sloth.speech.segments import Pause, Segment

CASES = sorted((Path(__file__).parent / "cases").glob("*.txt"))


@pytest.mark.parametrize("path", CASES, ids=[path.stem for path in CASES])
def test_case(path: Path) -> None:
    case = load_case(path)
    assert prepare(case.html, case.text or "", builtin_pronunciations()) == case.spoken


def test_a_spoken_line_splits_at_its_last_marker() -> None:
    assert parse_spoken_line("a >> b >> line") == Segment("a >> b", Pause.LINE)

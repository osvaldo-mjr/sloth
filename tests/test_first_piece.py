"""Where the first segment of a reading is cut, and when it is left whole."""

import pytest

from sloth.speech.first_piece import short_start
from sloth.speech.segments import Pause, Segment

TAIL = "e o resto da frase continua por mais um bom pedaço até passar do limite."


@pytest.mark.parametrize("mark", [",", ";", ":", "—"])
def test_a_long_first_segment_is_cut_after_its_first_mark(mark):
    rest = Segment("Outra frase, que fica como está.", Pause.END)
    cut = short_start([Segment(f"A conta fechou{mark} {TAIL}", Pause.SENTENCE, "en"), rest])
    assert cut == [Segment(f"A conta fechou{mark}", Pause.CLAUSE, "en"), Segment(TAIL, Pause.SENTENCE, "en"), rest]


def test_a_mark_too_near_the_start_is_passed_over_for_the_next_one():
    first, second = short_start([Segment(f"Sim, a conta fechou, {TAIL}", Pause.END)])
    assert first.text == "Sim, a conta fechou," and second == Segment(TAIL, Pause.END)


def test_the_shortest_piece_counts_the_characters_before_the_mark():
    assert short_start([Segment(f"{'a' * 12}, {TAIL}", Pause.END)])[0].text == "a" * 12 + ","
    assert len(short_start([Segment(f"{'a' * 11}, {TAIL}", Pause.END)])) == 1


def test_a_comma_inside_a_number_is_never_a_cut():
    first, _ = short_start([Segment(f"O aumento foi de 27,5 por cento, {TAIL}", Pause.END)])
    assert first.text == "O aumento foi de 27,5 por cento,"


@pytest.mark.parametrize("text", [
    "x" * 20 + ", " + "y" * 38,  # 60 characters: short enough to be waited for whole
    "Uma frase comprida sem nenhuma marca no meio dela que sirva para cortar aqui.",
    "Uma frase comprida cuja única marca vem no fim e nada tem depois dela mesmo, ",
])
def test_a_first_segment_with_no_place_to_cut_is_left_whole(text):
    segments = [Segment(text, Pause.END)]
    same = short_start(segments)
    assert same == segments and same is not segments


def test_only_the_first_segment_is_cut_and_no_segments_stay_none():
    segments = [Segment("Curta.", Pause.SENTENCE), Segment(f"A conta fechou, {TAIL}", Pause.END)]
    assert short_start(segments) == segments
    assert short_start([]) == []


def test_the_two_lengths_can_be_given():
    first, second = short_start([Segment("Oi, você", Pause.END)], shortest=2, whole=5)
    assert (first.text, second.text) == ("Oi,", "você")

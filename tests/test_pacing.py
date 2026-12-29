"""How the segments of a reading are cut to keep up with a voice slower than its own sound at the start, and where."""

import re
from itertools import pairwise

import pytest

from sloth.config import Settings
from sloth.speech.pacing import Cost, paced
from sloth.speech.segments import Pause, Segment

PAUSES = Settings().pauses_ms
WORDS = "palavra simples outra coisa normal texto corrido sem marca alguma dentro dele " * 4
FREE = Cost(fixed_s=0, per_character_s=0, margin_s=0)


def plain(length, pause=Pause.SENTENCE, language="pt"):
    """`length` characters of words with no mark and no connective among them."""
    text = WORDS[:length]
    return Segment(text[:-1] + "a" if text.endswith(" ") else text, pause, language)


def lateness(pieces, speed, cost=Cost()):
    """For each piece after the first, how long the sound before it has been over when it is ready."""
    late, made, ends = [], 0.0, None
    for piece in pieces:
        made += cost.fixed_s + cost.margin_s + cost.per_character_s * len(piece.text)
        if ends is not None:
            late.append(max(0.0, made - ends))
        starts = made if ends is None else max(made, ends)
        ends = starts + cost.spoken_s_per_character * len(piece.text) / speed + PAUSES[piece.pause] / 1000
    return late


def sizes(pieces):
    return [len(piece.text) for piece in pieces]


def first_cut(text, limit, language="pt"):
    return paced([Segment(text, Pause.END, language)], 1.5, PAUSES, FREE, first=limit)


def test_the_pieces_of_a_long_first_segment_grow_and_none_is_late():
    pieces = paced([plain(240)], 1.5, PAUSES)
    *cut, remainder = sizes(pieces)
    assert len(cut) >= 2 and cut[0] <= 60 and all(a <= b for a, b in pairwise(cut))
    assert max(lateness(pieces, 1.5)) < 1e-6


def test_a_reading_that_has_run_out_of_sound_waits_once_and_goes_on_from_a_piece_of_the_first_size():
    pieces = paced([Segment("Sim.", Pause.SENTENCE), plain(240)], 1.5, PAUSES)
    late = lateness(pieces, 1.5)
    assert late[0] > 0 and max(late[1:]) < 1e-6
    assert 40 < len(pieces[1].text) <= 60


@pytest.mark.parametrize("speed", [1.3, 1.5, 2.0])
def test_a_piece_is_late_only_when_no_piece_worth_making_would_have_been_ready(speed):
    cost, pieces = Cost(), paced([plain(240), plain(120), plain(240, Pause.END)], speed, PAUSES)
    for late, piece in zip(lateness(pieces, speed), pieces[1:]):
        in_time = len(piece.text) - late / cost.per_character_s  # characters
        assert late < 1e-6 or in_time < 12 or len(piece.text) < 2 * 12  # too short to be cut in two


def test_a_slower_speed_leaves_room_for_longer_pieces():
    slow, fast = (paced([plain(240)], speed, PAUSES) for speed in (1.3, 2.0))
    assert slow[0] == fast[0] and len(slow[1].text) > len(fast[1].text)


def test_a_longer_pause_leaves_room_for_a_longer_piece():
    short, long = (paced([plain(50, pause), plain(240)], 1.5, PAUSES) for pause in (Pause.CELL, Pause.HEADING))
    assert len(short[1].text) < len(long[1].text)


# Where a segment is cut.

@pytest.mark.parametrize("mark", [",", ";", ":", "—"])
def test_a_mark_is_the_first_choice_and_stays_with_its_piece(mark):
    text = f"A conta fechou agora{mark} e nada mudou desde então por aqui"
    assert first_cut(text, 34)[:1] == [Segment(f"A conta fechou agora{mark}", Pause.CLAUSE)]


def test_the_last_mark_that_fits_is_taken():
    assert first_cut("Uma coisa boa, outra coisa boa, mais uma coisa boa aqui", 40)[0].text == (
        "Uma coisa boa, outra coisa boa,")


def test_a_mark_in_the_first_half_of_the_room_is_passed_over_for_a_longer_piece():
    text = "A conta fechou, tudo certo desta vez mesmo sem nenhum problema novo"
    assert first_cut(text, 50)[0].text == "A conta fechou, tudo certo desta vez mesmo sem,"


def test_without_a_mark_the_cut_is_before_the_last_connective_and_the_piece_is_given_a_comma():
    first, second = first_cut("O programa abre o arquivo para conferir tudo agora", 40)[:2]
    assert first == Segment("O programa abre o arquivo,", Pause.CLAUSE)
    assert second.text.startswith("para conferir")


def test_english_has_its_own_connectives():
    text = "The program opens this file because nothing works here today again"
    assert first_cut(text, 46, "en")[0] == Segment("The program opens this file,", Pause.CLAUSE, "en")
    assert first_cut(text, 46, "pt")[0].text == "The program opens this file because nothing,"


def test_without_a_connective_the_cut_is_at_the_last_space_that_fits_the_comma_too():
    assert first_cut("palavra simples outra coisa normal texto", 28)[0].text == "palavra simples outra coisa,"
    assert first_cut("palavra simples outra coisa normal texto", 27)[0].text == "palavra simples outra,"


def test_a_piece_that_already_ends_a_sentence_is_given_no_comma():
    assert first_cut("Veja o arquivo novo. depois disso feche", 24)[0].text == "Veja o arquivo novo."


def test_no_cut_falls_inside_a_number():
    assert first_cut("subiu exatamente 27,5 agora mesmo outra vez", 22)[0].text == "subiu exatamente 27,5,"
    assert first_cut("subiu exatamente 27,5 agora mesmo outra vez", 21)[0].text == "subiu exatamente,"
    assert first_cut("custou exatamente 12 345 678 reais outra vez", 27)[0].text == "custou exatamente,"


def test_the_rest_is_never_a_word_alone():
    pieces = first_cut("palavra simples outra coisa normal texto", 38)
    assert [piece.text for piece in pieces] == ["palavra simples outra coisa,", "normal texto"]


@pytest.mark.parametrize("text", ["x" * 100, "curta " + "x" * 100, "12345678901 " + " ".join("9" * 40)])
def test_a_segment_with_no_place_to_cut_is_left_whole(text):
    assert first_cut(text, 40) == [Segment(text, Pause.END)]


# What comes back.

def test_the_text_is_kept_apart_from_the_added_commas_and_the_remainder_keeps_the_pause_and_the_language():
    segments = [plain(240, Pause.HEADING, "en"), Segment("Meio, e fim.", Pause.ITEM), plain(200, Pause.END)]
    pieces = paced(segments, 1.5, PAUSES)
    assert len(pieces) > len(segments)

    def letters(some):
        return re.sub(r"[,\s]", "", "".join(segment.text for segment in some))

    assert letters(pieces) == letters(segments)
    ends = [piece for piece in pieces if piece.pause is not Pause.CLAUSE]
    assert [(piece.pause, piece.language) for piece in ends] == [(s.pause, s.language) for s in segments]
    assert {piece.language for piece in pieces[:pieces.index(ends[0])]} == {"en"}


def test_segments_that_need_no_cut_come_back_equal_in_a_new_list():
    short = [Segment("Curta.", Pause.SENTENCE), Segment("Outra, também curta.", Pause.END)]
    same = paced(short, 1.5, PAUSES)
    assert same == short and same is not short
    assert paced([], 1.5, PAUSES) == []


def test_a_voice_that_costs_nothing_is_only_cut_at_the_first_piece():
    assert sizes(paced([plain(50), plain(240), plain(240)], 1.5, PAUSES, FREE)) == [50, 240, 240]

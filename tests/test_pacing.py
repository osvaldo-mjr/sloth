"""Which segments of a reading are cut for a voice that makes a whole piece before any of it sounds, and where."""

import pytest

from sloth.config import Settings
from sloth.speech.pacing import Cost, paced
from sloth.speech.segments import Pause, Segment

PAUSES = Settings().pauses_ms
FREE = Cost(fixed_s=0, per_character_s=0, margin_s=0)
CLAUSE = "uma parte da frase que segue adiante"  # 36 characters, no mark


def sentence(*clauses, mark=", ", pause=Pause.SENTENCE, language="pt"):
    return Segment(mark.join(clauses) + ".", pause, language)


def words(length, pause=Pause.SENTENCE, language="pt"):
    """`length` characters of words with no mark among them."""
    text = ("palavra simples outra coisa normal texto corrido sem marca alguma dentro dele " * 4)[:length]
    return Segment(text[:-1] + "a" if text.endswith(" ") else text, pause, language)


def sizes(pieces):
    return [len(piece.text) for piece in pieces]


def test_a_reading_of_ordinary_sentences_is_not_cut_at_all():
    reading = [sentence(CLAUSE, CLAUSE), sentence(CLAUSE, CLAUSE, CLAUSE), sentence(CLAUSE), sentence(CLAUSE, CLAUSE)]
    pieces = paced(reading, 1.5, PAUSES)
    assert pieces == reading
    assert pieces is not reading


def test_many_short_segments_in_a_row_are_never_cut():
    """The first rule counted its margin again on every piece, so short pieces made the next ones shorter for good."""
    reading = [sentence("um trecho curto", "com vírgula no meio") for _ in range(30)]
    assert paced(reading, 1.5, PAUSES) == reading
    assert paced(reading, 2.0, PAUSES) == reading


def test_a_first_segment_longer_than_the_opening_is_cut_at_its_last_mark_within_it():
    long = sentence(CLAUSE, CLAUSE, CLAUSE, CLAUSE, pause=Pause.PARAGRAPH, language="en")  # 151 characters
    first, rest = paced([long], 1.5, PAUSES, opening=110)
    assert first.text == f"{CLAUSE}, {CLAUSE},"
    assert rest.text == f"{CLAUSE}, {CLAUSE}."
    assert (first.pause, first.language) == (Pause.CLAUSE, "en")
    assert (rest.pause, rest.language) == (Pause.PARAGRAPH, "en")


def test_a_first_segment_within_the_opening_goes_whole_whatever_marks_it_has():
    short = sentence(CLAUSE, CLAUSE)
    assert paced([short], 1.5, PAUSES, opening=110) == [short]


def test_a_first_segment_with_no_mark_goes_whole_however_long_it_is():
    long = words(230)
    assert paced([long], 1.5, PAUSES, opening=110) == [long]


@pytest.mark.parametrize("mark", [", ", "; ", ": ", "— "])
def test_each_of_the_four_marks_is_a_place_and_stays_with_its_piece(mark):
    long = sentence(CLAUSE, CLAUSE, CLAUSE, CLAUSE, mark=mark)
    first, rest = paced([long], 1.5, PAUSES, opening=110)
    assert first.text.endswith(mark.strip())
    assert not rest.text.startswith((" ", mark.strip()))


def test_a_later_segment_expected_in_time_goes_whole():
    # 100 characters sound for 4.67 s at 1.5, and the pause adds 0.25 s: 180 characters are ready 0.5 s after that.
    reading = [words(100), sentence(*[CLAUSE] * 4, "e o fim")]  # 160 characters
    assert paced(reading, 1.5, PAUSES) == reading


def test_a_later_segment_that_would_be_late_is_cut_at_the_last_mark_that_is_in_time():
    reading = [words(100), sentence(*[CLAUSE] * 6)]  # 227 characters
    first, cut, rest = paced(reading, 1.5, PAUSES)
    assert first == reading[0]
    assert cut.text == ", ".join([CLAUSE] * 4) + ","  # 151 characters; the next mark would make 189
    assert rest.text == f"{CLAUSE}, {CLAUSE}."
    assert cut.pause is Pause.CLAUSE and rest.pause is Pause.SENTENCE


def test_a_later_segment_that_would_be_late_and_has_no_mark_goes_whole():
    reading = [words(40), words(230)]
    assert paced(reading, 1.5, PAUSES) == reading


def test_a_slower_speed_leaves_time_for_a_longer_segment():
    reading = [words(100), sentence(*[CLAUSE] * 5)]  # 189 characters
    assert len(paced(reading, 1.5, PAUSES)) == 3
    assert paced(reading, 1.3, PAUSES) == reading


def test_a_longer_pause_leaves_time_for_a_longer_segment():
    after_sentence = [words(100), sentence(*[CLAUSE] * 5)]
    after_heading = [words(100, pause=Pause.HEADING), sentence(*[CLAUSE] * 5)]
    assert len(paced(after_sentence, 1.5, PAUSES)) == 3
    assert paced(after_heading, 1.5, PAUSES) == after_heading


def test_no_piece_and_no_rest_is_shorter_than_the_least():
    early = Segment("Pois bem, " + words(200).text, Pause.SENTENCE, "pt")
    late = Segment(words(200).text + ", e fim.", Pause.SENTENCE, "pt")
    assert paced([early], 1.5, PAUSES, opening=110) == [early]
    assert paced([late], 1.5, PAUSES, opening=205) == [late]
    assert paced([words(100), late], 2.0, PAUSES) == [words(100), late]


def test_no_cut_falls_inside_a_number():
    amount = Segment(words(90).text + " 1.250,50 e mais 27,5 por cento " + words(60).text + ".", Pause.SENTENCE, "pt")
    assert paced([amount], 1.5, PAUSES, opening=110) == [amount]


def test_nothing_is_added_to_the_text_and_nothing_is_lost():
    reading = [sentence(*[CLAUSE] * 6), sentence(*[CLAUSE] * 6, mark="; "), sentence(*[CLAUSE] * 6)]
    pieces = paced(reading, 2.0, PAUSES)
    assert len(pieces) > len(reading)
    assert " ".join(piece.text for piece in pieces) == " ".join(segment.text for segment in reading)


def test_a_voice_that_costs_nothing_is_cut_only_at_a_long_opening():
    reading = [sentence(*[CLAUSE] * 6), sentence(*[CLAUSE] * 6), sentence(*[CLAUSE] * 6)]
    assert sizes(paced(reading, 2.0, PAUSES, FREE, opening=110)) == [75, 151, 227, 227]


def test_no_segments_give_no_pieces():
    assert paced([], 1.5, PAUSES) == []

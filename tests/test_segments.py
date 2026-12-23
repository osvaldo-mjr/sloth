"""Pins how blocks are cut into segments and which named pause follows each, what `prepare` reads from, and that a
very long line is prepared in time."""

import time

import pytest

from sloth.blocks import Block, Kind
from sloth.speech import prepare
from sloth.speech.segments import Pause, Segment, segments_from_blocks

B = Block
K = Kind
S = Segment
P = Pause


def test_lines_and_sentences_inside_a_paragraph():
    blocks = [B(K.PARAGRAPH, "Pronto. Agora abra o arquivo\nTroque a velocidade")]
    assert segments_from_blocks(blocks, {}) == [S("Pronto.", P.SENTENCE), S("Agora abra o arquivo", P.LINE), S("Troque a velocidade", P.END)]


def test_pauses_after_each_kind_of_block():
    blocks = [B(K.HEADING, "Título", level=2), B(K.PARAGRAPH, "Faça três coisas:"), B(K.ITEM, "Abra"), B(K.ITEM, "Salve"),
              B(K.ITEM, "Feche", number=1), B(K.CODE, "x = 1"), B(K.ROW, cells=("Motor", "", "Velocidade")),
              B(K.ROW, cells=("Placa", "17x")), B(K.PARAGRAPH, "Fim.")]
    assert segments_from_blocks(blocks, {}) == [
        S("Título", P.HEADING), S("Faça três coisas:", P.ITEM), S("Abra", P.ITEM), S("Salve", P.ITEM),
        S("1. Feche", P.PARAGRAPH), S("trecho de código", P.PARAGRAPH), S("Motor", P.CELL), S("Velocidade", P.LINE),
        S("Placa", P.CELL), S("17x", P.PARAGRAPH), S("Fim.", P.END)]


def test_a_paragraph_that_introduces_a_list_is_followed_by_the_item_pause():
    # The breath after "O que fazer:" is an item's, not a paragraph's, when what follows is the list it introduces.
    assert segments_from_blocks([B(K.PARAGRAPH, "Antes. O que fazer:"), B(K.ITEM, "Criar"), B(K.ITEM, "Avisar")], {}) == [
        S("Antes.", P.SENTENCE), S("O que fazer:", P.ITEM), S("Criar", P.ITEM), S("Avisar", P.END)]
    assert segments_from_blocks([B(K.PARAGRAPH, "Veja:"), B(K.CODE, "x"), B(K.ITEM, "a")], {}) == [
        S("Veja:", P.PARAGRAPH), S("trecho de código", P.PARAGRAPH), S("a", P.END)]  # the list must come next
    assert segments_from_blocks([B(K.PARAGRAPH, "Veja:"), B(K.PARAGRAPH, "isto"), B(K.ROW, cells=("a",))], {}) == [
        S("Veja:", P.PARAGRAPH), S("isto", P.PARAGRAPH), S("a", P.END)]
    assert segments_from_blocks([B(K.PARAGRAPH, "Veja isto"), B(K.ITEM, "a")], {}) == [
        S("Veja isto", P.PARAGRAPH), S("a", P.END)]  # no colon, the paragraph pause as always
    assert segments_from_blocks([B(K.HEADING, "Passos:"), B(K.ITEM, "a")], {}) == [S("Passos:", P.HEADING), S("a", P.END)]


def test_the_colon_is_looked_for_in_what_is_spoken():
    # What decides is the text the voice says: a colon followed by an emoji still introduces the list, and an empty
    # paragraph between the two is not a block that speaks.
    blocks = [B(K.PARAGRAPH, "O que fazer: 👇"), B(K.PARAGRAPH, "✅"), B(K.ITEM, "Criar")]
    assert segments_from_blocks(blocks, {}) == [S("O que fazer:", P.ITEM), S("Criar", P.END)]


def test_sentence_boundaries():
    text = 'O Dr. Silva usa 1.7 GB. "Certo?" Sim! Veja a pág. 3 e o item b. depois'
    assert [s.text for s in segments_from_blocks([B(K.PARAGRAPH, text)], {})] == [
        "O Dr. Silva usa 1 ponto 7 gigabaites.", '"Certo?"', "Sim!", "Veja a pág. 3 e o item b. depois"]


def test_a_word_longer_than_the_look_back_before_a_period_still_ends_the_sentence():
    word = "inconstitucionalissimamente" + "x" * 10  # 37 letters, more than the 20 looked back at
    assert [s.text for s in segments_from_blocks([B(K.PARAGRAPH, f"Foi {word}. Fim e o Dr. Silva. A b. c")], {})] == [
        f"Foi {word}.", "Fim e o Dr. Silva.", "A b. c"]


def test_long_sentence_is_cut_at_a_comma_with_a_clause_pause():
    text = ", ".join(["uma parte da frase bem comprida"] * 12)  # 394 characters; the comma stays with the piece on its left
    out = segments_from_blocks([B(K.PARAGRAPH, text)], {})
    assert all(len(s.text) <= 240 for s in out) and [s.pause for s in out] == [P.CLAUSE, P.END]
    assert " ".join(s.text for s in out) == text


def test_what_cleans_to_nothing_is_not_spoken():
    assert segments_from_blocks([B(K.PARAGRAPH, "✅ 🎉"), B(K.ITEM, "---"), B(K.ROW, cells=("", "✅"))], {}) == []


def test_pronunciations_and_emoji_together():
    assert segments_from_blocks([B(K.PARAGRAPH, "Feito ✅ memória RAM")], {"RAM": "ram"}) == [S("Feito memória ram", P.END)]


@pytest.mark.parametrize("unit", ["Isto é uma frase curta. ", "o Dr. e a Sra. ", "palavra ", "**a ", "*a ", "_a ",
                                  "__a ", "~~a ", "a" + " " * 50, "a" + " " * 99_998 + "b"])
def test_one_line_of_100000_characters_is_prepared_in_under_a_second(unit):
    # It runs on the shortcut's thread: until it returns nothing sounds and no press can stop anything.
    line = (unit * (100_000 // len(unit) + 1))[:100_000]
    began = time.perf_counter()
    segments = prepare(None, line, {})
    assert time.perf_counter() - began < 1.0
    assert segments


def test_prepare_prefers_html_and_falls_back_to_text():
    assert prepare("<ul><li>a</li><li>b</li></ul>", "a\nb", {}) == [S("a", P.ITEM), S("b", P.END)]
    assert prepare("<style>x{}</style>", "só texto", {}) == [S("só texto", P.END)]
    assert prepare(None, "", {}) == []


@pytest.mark.parametrize("text, expected", [
    ("Resumo: o erro vem da função load_settings.", ["Resumo:", "o erro vem da função load_settings."]),
    ("Atenção: o prazo é 05/01/2027!", ["Atenção:", "o prazo é 5 de janeiro de 2027!"]),
    ('Título: "Prazo renegociado"', ["Título:", '"Prazo renegociado"']),
    ("Recomendo a b: com o emprego, a história vira prova.", ["Recomendo a b:", "com o emprego, a história vira prova."]),
    ("Duas: uma. Três: quatro", ["Duas:", "uma.", "Três:", "quatro"]),
    ("Hora 10 : 20 fim", ["Hora 10 :", "20 fim"]),
])
def test_a_colon_followed_by_a_space_and_more_text_ends_a_piece(text, expected):
    out = segments_from_blocks([B(K.PARAGRAPH, text)], {})
    assert [s.text for s in out] == expected
    assert out[0].pause is P.SENTENCE


@pytest.mark.parametrize("text", ["A tela 16:9 é larga", "Abra ftp:x agora", r"Pasta C:\pasta aqui", "valor a:b ok"])
def test_a_colon_with_no_space_after_it_is_not_a_break(text):
    assert [s.text for s in segments_from_blocks([B(K.PARAGRAPH, text)], {})] == [text]


def test_a_colon_at_the_end_of_the_text_is_not_a_break():
    assert segments_from_blocks([B(K.PARAGRAPH, "Faça isto:  ")], {}) == [S("Faça isto:", P.END)]


def test_a_line_of_100000_characters_made_of_colons_is_prepared_in_under_a_second():
    line = ("a: " * 40_000)[:100_000]
    began = time.perf_counter()
    assert prepare(None, line, {})
    assert time.perf_counter() - began < 1.0


def test_an_aside_is_announced_in_the_segment_it_belongs_to():
    assert prepare(None, "O arquivo (config.json) fica na pasta.", {}) == [
        S("O arquivo, abre parênteses, config.json, fecha parênteses, fica na pasta.", P.END)]


def test_a_pronunciation_is_applied_to_what_an_aside_holds_and_to_its_plural():
    assert prepare(None, "Veja (applications) agora.", {"application": "apliqueichon"}) == [
        S("Veja, abre parênteses, apliqueichons, fecha parênteses, agora.", P.END)]


def test_a_quotation_of_a_whole_sentence_is_cut_where_its_sentences_end():
    assert prepare(None, 'Ele disse: "Vamos embora. Já é tarde." Depois saiu.', {}) == [
        S("Ele disse:", P.SENTENCE), S("abre aspas, Vamos embora.", P.SENTENCE), S("Já é tarde.", P.SENTENCE),
        S("Fecha aspas.", P.SENTENCE), S("Depois saiu.", P.END)]


@pytest.mark.parametrize("unit", ["(a ", ") ", '"a b c d ', '" ', "(a (b ", "a) ", "“a ”", " – ", "(" * 7, ") " * 3])
def test_one_line_of_100000_characters_of_marks_is_prepared_in_under_a_second(unit):
    line = (unit * (100_000 // len(unit) + 1))[:100_000]
    began = time.perf_counter()
    prepare(None, line, {})  # a line of marks alone says nothing, and the answer is only that it comes at once
    assert time.perf_counter() - began < 1.0


# English: each block in its own language.

EN_ONE = "The reader opens the file and checks that the settings are valid."
EN_TWO = "If the file is missing, the program writes it with the default values."
PT_ONE = "O leitor abre o arquivo e confere se as configurações estão certas."


def test_a_copy_all_in_english_gives_english_segments():
    blocks = [B(K.PARAGRAPH, EN_ONE), B(K.PARAGRAPH, EN_TWO)]
    assert segments_from_blocks(blocks, {}) == [S(EN_ONE, P.PARAGRAPH, "en"), S(EN_TWO, P.END, "en")]


def test_a_mixed_copy_gives_each_block_its_own_language():
    blocks = [B(K.PARAGRAPH, PT_ONE), B(K.PARAGRAPH, EN_ONE), B(K.PARAGRAPH, "Fim do texto, até amanhã.")]
    assert [s.language for s in segments_from_blocks(blocks, {})] == ["pt", "en", "pt"]


def test_without_english_every_block_is_portuguese_and_read_as_today():
    blocks = [B(K.PARAGRAPH, "It costs $9,000 (paid on 12/25/2026)."), B(K.CODE, "x = 1")]
    assert segments_from_blocks(blocks, {}, english=False) == [
        S("It costs 9000 dólares, abre parênteses, paid on 25 de dezembro de 2026, fecha parênteses.", P.PARAGRAPH),
        S("trecho de código", P.END)]
    assert segments_from_blocks(blocks, {})[0] == S(
        "It costs 9000 dollars, open parenthesis, paid on December 25, 2026, close parenthesis.", P.PARAGRAPH, "en")


def test_prepare_passes_english_on():
    assert prepare(None, EN_ONE, {}) == [S(EN_ONE, P.END, "en")]
    assert prepare(None, EN_ONE, {}, english=False) == [S(EN_ONE, P.END)]


def test_the_pronunciation_table_is_applied_to_portuguese_segments_only():
    table = {"file": "fáil"}
    blocks = [B(K.PARAGRAPH, "Abra o file que está na pasta."), B(K.PARAGRAPH, "Open the file that is in the folder.")]
    assert segments_from_blocks(blocks, table) == [S("Abra o fáil que está na pasta.", P.PARAGRAPH),
                                                   S("Open the file that is in the folder.", P.END, "en")]


def test_a_code_block_between_english_paragraphs_says_code_block():
    blocks = [B(K.PARAGRAPH, EN_ONE), B(K.CODE, "load_settings(path)"), B(K.PARAGRAPH, EN_TWO)]
    assert segments_from_blocks(blocks, {})[1] == S("code block", P.PARAGRAPH, "en")


def test_a_code_block_between_portuguese_paragraphs_still_says_trecho_de_codigo():
    blocks = [B(K.PARAGRAPH, PT_ONE), B(K.CODE, "load_settings(path)"), B(K.PARAGRAPH, PT_ONE)]
    assert segments_from_blocks(blocks, {})[1] == S("trecho de código", P.PARAGRAPH)


def test_an_undecided_heading_before_english_paragraphs_is_english_even_after_a_portuguese_one():
    blocks = [B(K.PARAGRAPH, PT_ONE), B(K.HEADING, "Next steps", level=2), B(K.PARAGRAPH, EN_ONE)]
    assert [(s.text, s.language) for s in segments_from_blocks(blocks, {})] == [
        (PT_ONE, "pt"), ("Next steps", "en"), (EN_ONE, "en")]


def test_an_undecided_paragraph_takes_the_language_before_it():
    blocks = [B(K.PARAGRAPH, PT_ONE), B(K.PARAGRAPH, "Next steps"), B(K.PARAGRAPH, EN_ONE)]
    assert [s.language for s in segments_from_blocks(blocks, {})] == ["pt", "pt", "en"]


def test_a_row_is_told_by_its_cells_joined():
    blocks = [B(K.ROW, cells=("The setting", "is read when the program starts")), B(K.PARAGRAPH, EN_ONE)]
    assert [s.language for s in segments_from_blocks(blocks, {})] == ["en", "en", "en"]


def test_english_titles_do_not_end_a_sentence():
    out = segments_from_blocks([B(K.PARAGRAPH, "Mr. Smith arrived at the office. He sat down at the desk.")], {})
    assert [(s.text, s.language) for s in out] == [("Mr. Smith arrived at the office.", "en"),
                                                   ("He sat down at the desk.", "en")]


@pytest.mark.parametrize("title", ["Mrs.", "Ms.", "Dr.", "vs.", "etc."])
def test_each_english_abbreviation_is_kept_with_what_follows_it(title):
    text = f"The note from {title} Brown was sent to the team and it is in the folder."
    assert [s.text for s in segments_from_blocks([B(K.PARAGRAPH, text)], {})] == [text]


def test_the_portuguese_abbreviations_are_not_changed_for_portuguese():
    text = "O Mr. Smith chegou ao escritório. Ele sentou e abriu o arquivo do projeto."
    assert [s.text for s in segments_from_blocks([B(K.PARAGRAPH, text)], {})] == [
        "O Mr.", "Smith chegou ao escritório.", "Ele sentou e abriu o arquivo do projeto."]


def test_numbered_english_items_keep_their_numbers():
    blocks = [B(K.ITEM, "Open the settings file in the editor", number=1),
              B(K.ITEM, "Change the speed and save the file", number=2)]
    assert segments_from_blocks(blocks, {}) == [S("1. Open the settings file in the editor", P.ITEM, "en"),
                                                S("2. Change the speed and save the file", P.END, "en")]


def test_an_english_line_of_100000_characters_is_prepared_in_under_a_second():
    line = ("The file is in the folder and it is read at the start. " * 2000)[:100_000]
    began = time.perf_counter()
    segments = prepare(None, line, {})
    assert time.perf_counter() - began < 1.0
    assert segments and segments[0].language == "en"

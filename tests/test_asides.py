"""Pins how `clean` says parentheses and quotations in words, what it leaves as written, what it does with a dash, and
that a line of 100,000 characters of any of them is cleaned in time."""

import time

import pytest

from sloth.speech.asides import parentheses_in_words, quotations_in_words
from sloth.speech.rules import clean

# -- parentheses -----------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("written, spoken", [
    ("O arquivo (config.json) fica na pasta.",
     "O arquivo, abre parênteses, config.json, fecha parênteses, fica na pasta."),
    ("Isso funciona (assim).", "Isso funciona, abre parênteses, assim, fecha parênteses."),  # no comma before the stop
    ("Isso (assim), depois.", "Isso, abre parênteses, assim, fecha parênteses, depois."),  # the comma is the author's
    ("Isso (assim); depois", "Isso, abre parênteses, assim, fecha parênteses; depois"),
    ("(Nota) o arquivo", "Abre parênteses, Nota, fecha parênteses, o arquivo"),  # the start of a paragraph
    ("Veja: (a nota) ali", "Veja: abre parênteses, a nota, fecha parênteses, ali"),  # a colon is a breath already
    ("Fim. (Nota) Depois", "Fim. Abre parênteses, Nota, fecha parênteses, Depois"),
])
def test_an_aside_in_parentheses_is_announced(written, spoken):
    assert clean(written) == spoken


def test_an_aside_that_holds_a_whole_sentence_keeps_its_own_full_stop():
    assert clean("Ele saiu. (Foi rápido.) Depois voltou.") == (
        "Ele saiu. Abre parênteses, Foi rápido. Fecha parênteses. Depois voltou.")
    assert clean("Ele saiu (foi rápido.) e voltou") == "Ele saiu, abre parênteses, foi rápido. Fecha parênteses, e voltou"


def test_an_aside_inside_an_aside_is_announced_twice():
    assert clean("um (dois (três) quatro) cinco") == (
        "um, abre parênteses, dois, abre parênteses, três, fecha parênteses, quatro, fecha parênteses, cinco")
    assert clean("um (dois (três))") == (
        "um, abre parênteses, dois, abre parênteses, três, fecha parênteses, fecha parênteses")


@pytest.mark.parametrize("text", [
    "As opções são (a) só pausa, (b) fala sempre e (c) nunca fala.", "(A) primeiro, (B) segundo",
    "Veja a nota (1) e a figura (12).", "(i) um, (ii) dois, (iv) quatro e (viii) oito", "passo (3) de (10)",
])
def test_a_letter_or_a_small_number_between_parentheses_numbers_an_item_and_is_left_as_written(text):
    assert clean(text) == text


@pytest.mark.parametrize("written, spoken", [
    ("em (2026) foi", "em, abre parênteses, 2026, fecha parênteses, foi"),
    ("memória (RAM) livre", "memória, abre parênteses, RAM, fecha parênteses, livre"),
    ("certo (ok) então", "certo, abre parênteses, ok, fecha parênteses, então"),
    ("foram (100) ao todo", "foram, abre parênteses, 100, fecha parênteses, ao todo"),
    ("a mistura (mix) ficou", "a mistura, abre parênteses, mix, fecha parênteses, ficou"),  # a word, not a numeral
])
def test_a_word_or_a_longer_number_between_parentheses_is_still_an_aside(written, spoken):
    assert clean(written) == spoken


def test_an_aside_before_a_dash_takes_no_comma_since_the_dash_is_the_breath():
    assert clean("o tipo (ver a nota) — nada muda — segue") == (
        "o tipo, abre parênteses, ver a nota, fecha parênteses — nada muda — segue")


@pytest.mark.parametrize("text", [
    "chame f(x) agora", "o arquivo(s) novo(s)", "use print() aqui", "g(x)(y)",  # glued to the word before
    "a) primeiro b) segundo", "1) abrir 2) fechar",  # a list marker has no partner
    "uma pausa () vazia", "e ( ) assim", "só ( ... ) isso",  # nothing that can be said between the marks
    "uma (parte sem fim", "uma parte) sem começo",  # no partner in the paragraph
    "boa :) ontem", "ok ;) tchau", "triste :( hoje",  # smileys
])
def test_what_is_not_an_aside_is_left_as_written(text):
    assert clean(text) == text


def test_a_smiley_inside_an_aside_does_not_close_it():
    assert clean("Veja (aqui :) e ali)") == "Veja, abre parênteses, aqui :) e ali, fecha parênteses"


def test_what_the_other_rules_read_is_read_inside_parentheses_too():
    assert clean("Custa (R$ 9,00) hoje") == "Custa, abre parênteses, 9 reais, fecha parênteses, hoje"
    assert clean("Saiu (05/01/2027).") == (
        "Saiu, abre parênteses, 5 de janeiro de 2027, fecha parênteses.")
    assert clean("Chega (15:30) em ponto") == "Chega, abre parênteses, 15 horas e 30 minutos, fecha parênteses, em ponto"
    assert clean("Pesa (2 GB) ao todo") == "Pesa, abre parênteses, 2 gigabaites, fecha parênteses, ao todo"


def test_a_link_has_lost_its_address_before_the_parentheses_are_read():
    assert clean("Veja [o guia](https://example.com/a) hoje") == "Veja o guia hoje"
    assert clean("Veja (https://example.com/a) hoje") == "Veja, abre parênteses, link example.com, fecha parênteses, hoje"


def test_an_aside_after_an_opening_quotation_mark_has_no_comma_before_it():
    assert clean('"(Nota) o arquivo"') == '"abre parênteses, Nota, fecha parênteses, o arquivo"'


# -- quotation marks -------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("written, spoken", [
    ('Ela disse "pode construir isso agora" e saiu.',
     "Ela disse, abre aspas, pode construir isso agora, fecha aspas, e saiu."),
    ("Ela disse “pode construir isso agora” e saiu.", "Ela disse, abre aspas, pode construir isso agora, fecha aspas, e saiu."),
    ("Ela disse «pode construir isso agora» e saiu.", "Ela disse, abre aspas, pode construir isso agora, fecha aspas, e saiu."),
    ("Ela disse 'pode construir isso agora' e saiu.", "Ela disse, abre aspas, pode construir isso agora, fecha aspas, e saiu."),
    ("Ela disse ‘pode construir isso agora’ e saiu.", "Ela disse, abre aspas, pode construir isso agora, fecha aspas, e saiu."),
    ('Ela disse: "pode construir isso agora".', "Ela disse: abre aspas, pode construir isso agora, fecha aspas."),
    ('"Pode construir isso agora", disse ela.', "Abre aspas, Pode construir isso agora, fecha aspas, disse ela."),
])
def test_a_quotation_of_four_words_or_more_is_announced(written, spoken):
    assert clean(written) == spoken


def test_a_quotation_of_a_full_sentence_with_its_own_full_stop():
    assert clean('Ele disse: "Vamos embora agora. Já é tarde." Depois saiu.') == (
        "Ele disse: abre aspas, Vamos embora agora. Já é tarde. Fecha aspas. Depois saiu.")


def test_three_words_between_marks_are_a_term_and_four_are_a_quotation():
    assert clean('Clique em "Salvar e sair" agora') == 'Clique em "Salvar e sair" agora'
    assert clean('Clique em "Salvar e sair já" agora') == "Clique em, abre aspas, Salvar e sair já, fecha aspas, agora"


def test_a_short_term_between_marks_is_as_written():
    assert clean('O botão "Salvar" fica ali.') == 'O botão "Salvar" fica ali.'
    assert clean("A palavra ‘casa’ existe.") == "A palavra ‘casa’ existe."


def test_straight_marks_that_are_inches_or_an_apostrophe_are_no_marks():
    assert clean('Uma tela de 15" e outra de 17" aqui') == 'Uma tela de 15" e outra de 17" aqui'
    assert clean("A gota d'água não é a que o rio traz hoje") == "A gota d'água não é a que o rio traz hoje"
    assert clean("I don't think so, but she doesn't know") == "I don't think so, but she doesn't know"
    assert clean("Os cães' donos e os gatos' donos moram aqui") == "Os cães' donos e os gatos' donos moram aqui"


def test_a_word_group_of_apostrophes_still_counts_as_a_quotation():
    # The apostrophes inside words are no marks, so these two are the pair, and `d'água` is one word.
    assert clean("Disse 'a gota d'água caiu' ontem") == "Disse, abre aspas, a gota d'água caiu, fecha aspas, ontem"


def test_a_mark_with_no_partner_is_left_as_written():
    assert clean('Ela disse "pode construir isso agora e saiu.') == 'Ela disse "pode construir isso agora e saiu.'
    assert clean("Ela disse pode construir isso agora” e saiu.") == "Ela disse pode construir isso agora” e saiu."


def test_quotation_marks_inside_parentheses_and_the_reverse():
    assert clean('Veja ("pode construir isso agora") ali') == (
        "Veja, abre parênteses, abre aspas, pode construir isso agora, fecha aspas, fecha parênteses, ali")
    assert clean('Ele disse "veja (o arquivo novo) agora mesmo" e foi') == (
        "Ele disse, abre aspas, veja, abre parênteses, o arquivo novo, fecha parênteses, agora mesmo, fecha aspas, e foi")


def test_a_quotation_inside_a_quotation_is_announced_twice():
    assert clean("Disse “ele falou ‘pode construir isso agora’ ontem” e saiu") == (
        "Disse, abre aspas, ele falou, abre aspas, pode construir isso agora, fecha aspas, ontem, fecha aspas, e saiu")


# -- dashes ----------------------------------------------------------------------------------------------------------


def test_an_em_dash_inside_a_sentence_is_left_to_the_voice_which_breathes_at_it():
    assert clean("O leitor — que roda na placa — ficou rápido.") == "O leitor — que roda na placa — ficou rápido."


def test_a_spaced_en_dash_is_a_comma_because_the_voice_does_not_say_it():
    assert clean("O leitor – que roda na placa – ficou rápido.") == "O leitor, que roda na placa, ficou rápido."
    assert clean("Pronto, – disse ele") == "Pronto, disse ele"
    assert clean("Pronto –") == "Pronto"


def test_a_dash_that_opens_a_line_of_dialogue_is_dropped():
    assert clean("— Olá, tudo bem?") == "Olá, tudo bem?"
    assert clean("–Olá, tudo bem?") == "Olá, tudo bem?"
    assert clean("— Olá — disse ele — tudo bem?") == "Olá — disse ele — tudo bem?"


def test_hyphens_ranges_and_unspaced_dashes_are_never_touched():
    assert clean("guarda-chuva e e-mail") == "guarda-chuva e e-mail"
    assert clean("de 10 – 20 itens") == "de 10 – 20 itens"
    assert clean("2026–2027 e 2028—2029") == "2026–2027 e 2028—2029"
    assert clean("um - dois") == "um - dois"


# -- in an English passage --------------------------------------------------------------------------------------------
# The same rule with other words: what is an aside, four words for a quotation and the commas are not the language's.


@pytest.mark.parametrize("written, spoken", [
    ("The file (config.json) is in the folder.",
     "The file, open parenthesis, config.json, close parenthesis, is in the folder."),
    ("It works (like this).", "It works, open parenthesis, like this, close parenthesis."),
    ("(Note) the file", "Open parenthesis, Note, close parenthesis, the file"),
    ("He left. (It was quick.) Then he came back.",
     "He left. Open parenthesis, It was quick. Close parenthesis. Then he came back."),
])
def test_an_aside_in_parentheses_is_announced_in_english(written, spoken):
    assert clean(written, "en") == spoken


@pytest.mark.parametrize("text", ["call f(x) now", "the options are (a) one and (b) two", "see note (1) here"])
def test_what_is_not_an_aside_is_left_as_written_in_english_too(text):
    assert clean(text, "en") == text


@pytest.mark.parametrize("written, spoken", [
    ('She said "you can build it now" and left.', "She said, quote, you can build it now, end quote, and left."),
    ("She said “you can build it now” and left.", "She said, quote, you can build it now, end quote, and left."),
    ('"You can build it now", she said.', "Quote, You can build it now, end quote, she said."),
    ('He said: "Let us go now. It is late." Then he left.',
     "He said: quote, Let us go now. It is late. End quote. Then he left."),
])
def test_a_quotation_of_four_words_or_more_is_announced_in_english(written, spoken):
    assert clean(written, "en") == spoken


def test_three_words_between_marks_are_a_term_in_english_too():
    assert clean('Click "Save and exit" now', "en") == 'Click "Save and exit" now'
    assert clean("I don't think it's the dogs' owners", "en") == "I don't think it's the dogs' owners"


def test_the_words_of_an_aside_and_a_quotation_are_portuguese_unless_others_are_given():
    assert parentheses_in_words("o arquivo (config.json) aqui") == (
        "o arquivo, abre parênteses, config.json, fecha parênteses, aqui")
    assert quotations_in_words('ela disse "pode construir isso agora" e saiu') == (
        "ela disse, abre aspas, pode construir isso agora, fecha aspas, e saiu")
    assert parentheses_in_words("o arquivo (config.json) aqui", "open parenthesis", "close parenthesis") == (
        "o arquivo, open parenthesis, config.json, close parenthesis, aqui")


# -- the worst lines ---------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("unit", [
    "(", ")", "()", "(a", "a)", "(a)", "((((", "))))", "(a(b(c", "(a) ", "( ", ") ", ":) ", ":( ", "f(x) ", "a) ",
    '"', "“", "”", '"a', 'a" ', '"a b c d" ', '"a b c d ', "'", "'a b c d' ", "‘a ’ ", "d'a ", '" ', '15" ',
    '"("', '(")', "“‘", "”’", "«»", "«a b c d» ", "» ", " – ", "– a ", "—", "1–2 ", "a – b ", "10 – 20 ",
])
def test_a_line_of_100000_characters_of_marks_is_cleaned_in_under_a_second(unit):
    line = (unit * (100_000 // len(unit) + 1))[:100_000]
    began = time.perf_counter()
    clean(line)
    assert time.perf_counter() - began < 1.0


def test_a_line_of_50000_nested_parentheses_is_cleaned_in_under_a_second():
    line = "(a " * 50_000 + ")" * 50_000
    began = time.perf_counter()
    spoken = clean(line)
    assert time.perf_counter() - began < 1.0
    assert spoken.lower().count("abre parênteses") == 50_000 and spoken.count("fecha parênteses") == 50_000

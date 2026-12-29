"""Numbers written out in Brazilian Portuguese: what each written form says, and what is left as it was written."""

import time

import pytest

from sloth.speech.number_words import numbers_in_words

INTEGERS = {
    "0": "zero", "1": "um", "2": "dois", "14": "catorze", "16": "dezesseis", "17": "dezessete", "19": "dezenove",
    "20": "vinte", "21": "vinte e um", "99": "noventa e nove", "100": "cem", "101": "cento e um", "200": "duzentos",
    "980": "novecentos e oitenta", "1000": "mil", "1005": "mil e cinco", "1100": "mil e cem", "1101": "mil cento e um",
    "1250": "mil duzentos e cinquenta", "1500": "mil e quinhentos", "2027": "dois mil e vinte e sete",
    "100000": "cem mil", "101200": "cento e um mil e duzentos",
    "1000000": "um milhão", "1000001": "um milhão e um", "1001000": "um milhão e mil",
    "2500000": "dois milhões e quinhentos mil",
    "2500250": "dois milhões quinhentos mil duzentos e cinquenta",
    "1000000000": "um bilhão", "3000000000": "três bilhões",
    "999999999999": "novecentos e noventa e nove bilhões novecentos e noventa e nove milhões "
                    "novecentos e noventa e nove mil novecentos e noventa e nove",
}
SEPARATORS = {
    "1.250": "mil duzentos e cinquenta",
    "12.345.678": "doze milhões trezentos e quarenta e cinco mil seiscentos e setenta e oito",
    "27,5": "vinte e sete vírgula cinco", "0,25": "zero vírgula vinte e cinco", "1,05": "um vírgula zero cinco",
    "2,00": "dois vírgula zero zero", "1.250,75": "mil duzentos e cinquenta vírgula setenta e cinco",
    "3.12": "três ponto doze", "1.2.3": "um ponto dois ponto três", "0.125": "zero ponto cento e vinte e cinco",
    "1,2,3": "um vírgula dois vírgula três",
}
PERCENT = {
    "27,5%": "vinte e sete vírgula cinco por cento", "100 %": "cem por cento", "1%": "um por cento",
    "de 10% a 20%.": "de dez por cento a vinte por cento.",
}
FEMININE = {
    "1 hora": "uma hora", "2 horas": "duas horas", "22 páginas": "vinte e duas páginas", "1 vez": "uma vez",
    "200 pessoas": "duzentas pessoas", "2342 linhas": "duas mil trezentas e quarenta e duas linhas",
    "2000000 palavras": "dois milhões palavras", "2,5 horas": "duas vírgula cinco horas", "2 Horas": "duas Horas",
    "2 dias": "dois dias", "2 problemas": "dois problemas", "2, horas": "dois, horas", "1 horário": "um horário",
    "2 vírgulas": "duas vírgulas",
}
DIGIT_BY_DIGIT = {
    "007": "zero zero sete", "0800": "zero oito zero zero", "00": "zero zero",
    "1234567890123": "um dois três quatro cinco seis sete oito nove zero um dois três",
}
LEFT = ["v2", "h264", "3D", "B12", "1º", "2ª", "v2.5", "2.5a", "10²", "arquivo_12", "",
        "Nada aqui, nem um número; só %."]
AROUND = {
    "em 1250 reais, contra": "em mil duzentos e cinquenta reais, contra",
    "Foi em 2027.": "Foi em dois mil e vinte e sete.", "(3)": "(três)", "10-20": "dez-vinte", "1. Abrir": "um. Abrir",
    "a  5  b\n6": "a  cinco  b\nseis", "4, 5 e 6": "quatro, cinco e seis",
}
SENTENCES = {
    "A conta fechou em 1250 reais, contra 980 reais e 50 centavos no mês passado.":
        "A conta fechou em mil duzentos e cinquenta reais, contra novecentos e oitenta reais e cinquenta centavos no "
        "mês passado.",
    "O aumento foi de 27,5%, quase todo por causa das 3 licenças novas.":
        "O aumento foi de vinte e sete vírgula cinco por cento, quase todo por causa das três licenças novas.",
    "O próximo vencimento é em 15 de janeiro de 2027, e a reunião para revisar isso ficou para as 14 horas e 30 "
    "minutos de quinta-feira.":
        "O próximo vencimento é em quinze de janeiro de dois mil e vinte e sete, e a reunião para revisar isso ficou "
        "para as catorze horas e trinta minutos de quinta-feira.",
}


@pytest.mark.parametrize("written, said", [
    case for table in (INTEGERS, SEPARATORS, PERCENT, FEMININE, DIGIT_BY_DIGIT, AROUND, SENTENCES)
    for case in table.items()])
def test_a_number_is_said_in_words(written, said):
    assert numbers_in_words(written) == said


@pytest.mark.parametrize("text", LEFT)
def test_what_is_no_number_by_itself_is_left_as_it_was_written(text):
    assert numbers_in_words(text) == text


@pytest.mark.parametrize("line", ["a" * 100_000, "1" * 100_000, "1." * 50_000, "1 " * 50_000, "a1" * 50_000])
def test_a_long_line_costs_its_length(line):
    start = time.perf_counter()
    numbers_in_words(line)
    assert time.perf_counter() - start < 2

"""Pins what `clean` leaves of one piece of text: one assertion per case a listener would notice."""

import time

import pytest

from sloth.speech.rules import clean


def test_emoji_and_what_travels_with_them_are_not_read():
    assert clean("Feito ✅ O leitor") == "Feito O leitor"
    assert clean("aperte o atalho 🎉") == "aperte o atalho"
    assert clean("👨‍👩‍👧 família 🇧🇷 ok 👍🏽") == "família ok"
    assert clean("1️⃣ primeiro") == "1 primeiro"
    assert clean("⚠️ Atenção") == "Atenção"


def test_a_text_symbol_drawn_as_an_emoji_goes_whole():
    # ℹ and ‼ are text symbols; the selector after them draws them as emoji, and as emoji they go, base and all.
    assert clean("ℹ️ Dica: use o atalho") == "Dica: use o atalho"
    assert clean("Pronto‼️ Agora") == "Pronto Agora"
    assert clean("Sério⁉️") == "Sério"
    assert clean("Pronto‼ Agora") == "Pronto‼ Agora"  # without the selector it is punctuation the author wrote
    assert clean("A ↔️ B") == "A, B"  # an arrow drawn as an emoji is still an arrow


def test_a_removed_emoji_leaves_no_gap_before_punctuation_or_an_emphasis_marker():
    assert clean("Pronto ✅.") == "Pronto."
    assert clean("Feito 🎉, e agora") == "Feito, e agora"
    assert clean("*Feito ✅*") == "Feito"
    assert clean("(veja 👇)") == "Abre parênteses, veja, fecha parênteses"
    assert clean("Feito✅O") == "Feito O"  # glued between two words, it still separates them
    assert clean("a . b") == "a . b"  # spacing the author wrote is left as written


def test_markdown_leftovers():
    assert clean("**negrito** e `código` e _itálico_ e ~~riscado~~") == "negrito e código e itálico e riscado"
    assert clean("## Título") == "Título"
    assert clean("[kokoro-onnx](https://github.com/x/y) e ![logo](a.png)") == "kokoro-onnx e logo"


def test_emphasis_never_spans_its_own_marker():
    # What keeps the rule linear on a line full of openers, and what it costs.
    assert clean("**2*3 é seis** e *1 + 1*") == "2*3 é seis e 1 + 1"
    assert clean("_snake_case_") == "_snake_case_"


def test_a_bare_address_is_read_by_its_host():
    assert clean("veja https://www.github.com/x/y/releases agora") == "veja link github.com agora"


def test_arrows_become_commas():
    assert clean("A → B => C") == "A, B, C"


def test_symbols_inside_words_and_maths_stay():
    assert clean("snake_case, C# e 2*3") == "snake_case, C# e 2*3"
    assert clean("2**3 + 2**4") == "2**3 + 2**4"
    assert clean("`x**2` ou `x**3`") == "x**2 ou x**3"


@pytest.mark.parametrize("written, spoken", [
    ("2 GB", "2 gigabaites"), ("16GB", "16 gigabaites"), ("1 GB", "1 gigabaite"), ("1,5 GB", "1,5 gigabaites"),
    ("1.7 GB", "1 ponto 7 gigabaites"), ("2.5 GB", "2 ponto 5 gigabaites"), ("2.1 GB", "2 ponto 1 gigabaites"),
    ("2.5GB", "2 ponto 5 gigabaites"), ("1,0 GB", "1,0 gigabaites"), ("512 KB", "512 quilobaites"),
    ("64 kB", "64 quilobaites"), ("1 MB", "1 megabaite"), ("300 MB", "300 megabaites"), ("2 TB", "2 terabaites"),
    ("1.000 GB", "1000 gigabaites"), ("10.000 MB", "10000 megabaites"), ("10,000 MB", "10,000 megabaites"), ("2\u00a0GB", "2 gigabaites"), ("**2 GB**", "2 gigabaites"),
    ("cerca de 2 GB livres.", "cerca de 2 gigabaites livres."), ("6 GB, 8 GB e 12GB", "6 gigabaites, 8 gigabaites e 12 gigabaites"),
])
def test_a_size_after_a_number_is_said_as_a_word(written, spoken):
    assert clean(written) == spoken


@pytest.mark.parametrize("text", ["GB", "o GB é a unidade", "2 GBs", "2 gb", "x2 GB", "2GBit",
                                  "v1.2.3 GB", "2 Gb"])
def test_a_size_without_a_number_before_it_is_left_alone(text):
    assert clean(text) == text


@pytest.mark.parametrize("written, spoken", [
    ("15h30", "15 horas e 30 minutos"), ("15h", "15 horas"), ("15h00", "15 horas"), ("8h05", "8 horas e 5 minutos"),
    ("9h01", "9 horas e 1 minuto"), ("15h30min", "15 horas e 30 minutos"), ("08h", "8 horas"),
    ("1h", "uma hora"), ("1h15", "uma hora e 15 minutos"), ("2h", "duas horas"), ("21h", "vinte e uma horas"),
    ("22h10", "vinte e duas horas e 10 minutos"), ("0h30", "zero hora e 30 minutos"), ("23h59", "23 horas e 59 minutos"),
    ("às 15h30, na sala 2.", "às 15 horas e 30 minutos, na sala 2."), ("das 9h às 18h", "das 9 horas às 18 horas"),
    ("9h-18h", "9 horas-18 horas"),
])
def test_a_time_is_said_in_hours_and_minutes(written, spoken):
    assert clean(written) == spoken


@pytest.mark.parametrize("text", ["15horas", "3h2", "H2O", "25h", "10h75", "h30", "15H30", "1.5h", "15h30m", "abc15h"])
def test_what_only_looks_like_a_time_is_left_alone(text):
    assert clean(text) == text


@pytest.mark.parametrize("written, spoken", [
    # the owner's report: "quinze, trinta"
    ("15:30", "15 horas e 30 minutos"), ("9:05", "9 horas e 5 minutos"), ("8:00", "8 horas"), ("09:01", "9 horas e 1 minuto"),
    ("1:15", "uma hora e 15 minutos"), ("2:00", "duas horas"), ("21:30", "vinte e uma horas e 30 minutos"),
    ("0:30", "zero hora e 30 minutos"), ("00:00", "zero hora"), ("23:59", "23 horas e 59 minutos"),
    ("15:30:45", "15 horas, 30 minutos e 45 segundos"), ("15:00:01", "15 horas e 1 segundo"),
    ("15:30:00", "15 horas e 30 minutos"), ("01:01:01", "uma hora, 1 minuto e 1 segundo"),
    ("3:30 PM", "15 horas e 30 minutos"), ("3:30PM", "15 horas e 30 minutos"), ("3:30 pm", "15 horas e 30 minutos"),
    ("3:30 p.m. e depois", "15 horas e 30 minutos e depois"), ("3:30 P.M.", "15 horas e 30 minutos."),
    ("às 3:30 p.m. Depois", "às 15 horas e 30 minutos. Depois"), ("3:30 pm.", "15 horas e 30 minutos."),
    ("12:15 am", "zero hora e 15 minutos"), ("12:00 AM", "zero hora"), ("12:30 PM", "12 horas e 30 minutos"),
    ("9:00 Am", "9 horas"), ("11:59:59 PM", "23 horas, 59 minutos e 59 segundos"),
    ("às 15:30, na sala", "às 15 horas e 30 minutos, na sala"), ("9:00-18:00", "9 horas-18 horas"),
    ("15:30.", "15 horas e 30 minutos."), ("(15:30)", "Abre parênteses, 15 horas e 30 minutos, fecha parênteses"), ("9:00 amanhã", "9 horas amanhã"),
])
def test_a_time_written_with_a_colon_is_said_in_hours_and_minutes(written, spoken):
    assert clean(written) == spoken


@pytest.mark.parametrize("text", [
    "16:9", "2:1", "3:2", "Nota: 10", "a15:30", "15:300", "1:2:3:4", "10:20:30:40", "24:00", "25:10", "10:60",
    "15:3", "15:30abc", "15:30h", "13:30 PM", "0:30 AM", "15:30.5", "1,15:30", "x:15:30",
])
def test_what_only_looks_like_a_time_with_a_colon_is_left_alone(text):
    assert clean(text) == text


@pytest.mark.parametrize("written, spoken", [
    # the owner's report: "zero cinco zero um dois mil e vinte e sete" and "... menos doze menos vinte e três"
    ("05/01/2027", "5 de janeiro de 2027"), ("5/1/2027", "5 de janeiro de 2027"), ("05-01-2027", "5 de janeiro de 2027"),
    ("05.01.2027", "5 de janeiro de 2027"), ("01/01/2027", "1º de janeiro de 2027"), ("31/12/1999", "31 de dezembro de 1999"),
    ("29/02/2028", "29 de fevereiro de 2028"), ("30/06/2026", "30 de junho de 2026"),
    ("12/25/2026", "25 de dezembro de 2026"),  # the Brazilian order is impossible, the American one is not
    ("2026-12-23", "23 de dezembro de 2026"), ("2026/12/23", "23 de dezembro de 2026"), ("2026-1-5", "5 de janeiro de 2026"),
    ("2026-12-23 15:30", "23 de dezembro de 2026 às 15 horas e 30 minutos"),
    ("2026-12-23T15:30:00", "23 de dezembro de 2026 às 15 horas e 30 minutos"),
    ("2026-12-23T15:30:45", "23 de dezembro de 2026 às 15 horas, 30 minutos e 45 segundos"),
    ("05/01/2027 15:30", "5 de janeiro de 2027 às 15 horas e 30 minutos"),
    ("2026-12-23 3:30 PM", "23 de dezembro de 2026 às 15 horas e 30 minutos"),
    ("2027-01-01 01:00", "1º de janeiro de 2027 à uma hora"), ("2027-01-01 00:30", "1º de janeiro de 2027 à zero hora e 30 minutos"),
    ("2026-12-23 às 15:30", "23 de dezembro de 2026 às 15 horas e 30 minutos"),
    ("2026-12-23 25:00", "23 de dezembro de 2026 25:00"),  # no time of day, so only the date is said
    ("o prazo é 05/01/2027!", "o prazo é 5 de janeiro de 2027!"), ("em 05/01/2027. Depois", "em 5 de janeiro de 2027. Depois"),
    ("de 05/01/2027 a 10/01/2027", "de 5 de janeiro de 2027 a 10 de janeiro de 2027"), ("(2026-12-23)", "Abre parênteses, 23 de dezembro de 2026, fecha parênteses"),
])
def test_a_date_is_said_with_its_month_by_name(written, spoken):
    assert clean(written) == spoken


@pytest.mark.parametrize("text", [
    "05/01", "24/7", "50/50", "1/2", "05/01/27", "05.01.27", "2026-12-23-sloth-design.md", "v2026-12-23", "99/99/2027",
    "29/02/2027", "31/04/2027", "00/01/2027", "05/00/2027", "13/13/2027", "05/01-2027", "2026-13-01", "2026-12-32",
    "05/01/20270", "105/01/2027", "05/01/2027/03", "a/05/01/2027", "2026-12-23T15:30:00Z", "05/01/0999", "2026-12-23abc",
])
def test_what_only_looks_like_a_date_is_left_alone(text):
    assert clean(text) == text


@pytest.mark.parametrize("written, spoken", [
    ("05.01.2027", "5 de janeiro de 2027"),  # a date with dots is no version and no thousands
    ("$9,000.50", "9000 dólares e 50 centavos"), ("R$ 1.234,56", "1234 reais e 56 centavos"),
    ("$2.5M", "2,5 milhões de dólares"),  # money keeps its own reading
    ("2.5 GB", "2 ponto 5 gigabaites"),  # a size with a decimal
    ("15h30", "15 horas e 30 minutos"),  # untouched by the colon rule
    ("Em 05.01.2027 às 9:30 PM, 2.5 GB custam $9,000.50 para 10.000 pessoas, das 15h30 às 16:00.",
     "Em 5 de janeiro de 2027 às vinte e uma horas e 30 minutos, 2 ponto 5 gigabaites custam 9000 dólares e 50 centavos "
     "para 10000 pessoas, das 15 horas e 30 minutos às 16 horas."),
])
def test_the_rules_for_numbers_dates_and_times_do_not_undo_each_other(written, spoken):
    assert clean(written) == spoken


def test_a_time_written_with_an_h_is_untouched_by_the_colon_rule():
    assert clean("das 15h30 às 16:00") == "das 15 horas e 30 minutos às 16 horas"


@pytest.mark.parametrize("written, spoken", [
    # the owner's report: "dólar nove vírgula zero zero zero"
    ("$9,000", "9000 dólares"), ("$9.000", "9000 dólares"), ("$1,234,567", "1234567 dólares"),
    ("$1.234.567", "1234567 dólares"), ("$1", "1 dólar"), ("$ 5", "5 dólares"), ("$0", "0 dólares"),
    ("R$ 1,00", "1 real"), ("R$1,00", "1 real"), ("R$ 9.000,00", "9000 reais"), ("R$ 1.234,56", "1234 reais e 56 centavos"),
    ("R$\u00a050", "50 reais"), ("$9,000.50", "9000 dólares e 50 centavos"), ("$1.01", "1 dólar e 1 centavo"),
    ("$0.50", "50 centavos"), ("$0,01", "1 centavo"), ("$9.5", "9 dólares e 50 centavos"), ("$1,5", "1 dólar e 50 centavos"),
    ("US$ 100", "100 dólares"), ("US$100", "100 dólares"), ("U$ 100", "100 dólares"), ("USD 100", "100 dólares"),
    ("BRL 30", "30 reais"), ("EUR 20", "20 euros"), ("GBP 5", "cinco libras"),
    ("9,000 USD", "9000 dólares"), ("9.000 BRL", "9000 reais"), ("20 EUR", "20 euros"), ("5 GBP", "cinco libras"),
    ("€ 20", "20 euros"), ("€20", "20 euros"), ("20€", "20 euros"), ("20 €", "20 euros"), ("€1", "1 euro"),
    ("1.234,56 €", "1234 euros e 56 centavos"), ("$1000000", "1000000 de dólares"), ("$1,000,000", "1000000 de dólares"),
    ("$1,200,000", "1200000 dólares"), ("**$9,000**", "9000 dólares"),
])
def test_an_amount_of_money_is_said_as_a_number_and_its_currency(written, spoken):
    assert clean(written) == spoken


@pytest.mark.parametrize("written, spoken", [
    ("$9k", "9 mil dólares"), ("$9K", "9 mil dólares"), ("$9 mil", "9 mil dólares"), ("$9 thousand", "9 mil dólares"),
    ("$1k", "mil dólares"), ("R$ 1 mil", "mil reais"), ("$1.5k", "1,5 mil dólares"),
    ("$2.5M", "2,5 milhões de dólares"), ("$2.5 million", "2,5 milhões de dólares"),
    ("US$ 2,5 milhões", "2,5 milhões de dólares"), ("$2.50M", "2,5 milhões de dólares"), ("$2.0M", "2 milhões de dólares"),
    ("$1M", "1 milhão de dólares"), ("R$ 1 milhão", "1 milhão de reais"), ("R$ 2 mi", "2 milhões de reais"),
    ("$3B", "3 bilhões de dólares"), ("$3bn", "3 bilhões de dólares"), ("$3 billion", "3 bilhões de dólares"),
    ("R$ 3 bilhões", "3 bilhões de reais"), ("R$ 3 bi", "3 bilhões de reais"), ("$1 billion", "1 bilhão de dólares"),
    ("$2T", "2 trilhões de dólares"), ("$1 trillion", "1 trilhão de dólares"), ("R$ 4 trilhões", "4 trilhões de reais"),
    ("€2M", "2 milhões de euros"), ("2 milhões EUR", "2 milhões de euros"), ("$1,500M", "1500 milhões de dólares"),
])
def test_a_magnitude_after_an_amount_is_said_before_its_currency(written, spoken):
    assert clean(written) == spoken


@pytest.mark.parametrize("written, spoken", [
    # "libra" is feminine and the voice reads every digit as masculine ("dois libras"), so pounds are written out.
    ("£5", "cinco libras"), ("£1", "uma libra"), ("£2", "duas libras"), ("£21", "vinte e uma libras"),
    ("£12", "doze libras"), ("£14", "quatorze libras"), ("£100", "cem libras"), ("£101", "cento e uma libras"),
    ("£200", "duzentas libras"), ("£1,000", "mil libras"), ("£1,500", "mil e quinhentas libras"),
    ("£1,234", "mil duzentas e trinta e quatro libras"), ("£2,000", "duas mil libras"),
    ("£22,222", "vinte e duas mil duzentas e vinte e duas libras"), ("£1.50", "uma libra e 50 centavos"),
    ("£0.50", "50 centavos"), ("£2k", "duas mil libras"), ("£1k", "mil libras"), ("£2.5k", "2,5 mil libras"),
    ("£2M", "2 milhões de libras"), ("£1,000,000", "1000000 de libras"),
])
def test_pounds_are_said_in_the_feminine(written, spoken):
    assert clean(written) == spoken


@pytest.mark.parametrize("written, spoken", [
    ("$5-$10", "5 dólares-10 dólares"), ("$5 e $10", "5 dólares e 10 dólares"),
    ("de R$ 1.000 a R$ 2.000,50.", "de 1000 reais a 2000 reais e 50 centavos."),
    ("$9,000, $2.5M e 50€", "9000 dólares, 2,5 milhões de dólares e 50 euros"),
    ("custa $9,000. Depois", "custa 9000 dólares. Depois"), ("($9,000)", "Abre parênteses, 9000 dólares, fecha parênteses"),
    ("$9 milhas", "9 dólares milhas"),
    ("$5 por 2 GB, às 15h30", "5 dólares por 2 gigabaites, às 15 horas e 30 minutos"),
])
def test_each_amount_in_a_range_or_a_list_is_said_on_its_own(written, spoken):
    assert clean(written) == spoken


@pytest.mark.parametrize("written, spoken", [
    # the number rules run after the money rule and never undo what it said
    ("$9,000.50", "9000 dólares e 50 centavos"), ("R$ 1.234,56", "1234 reais e 56 centavos"),
    ("$2.5M", "2,5 milhões de dólares"), ("$1.5k", "1,5 mil dólares"), ("$1,500M", "1500 milhões de dólares"),
    ("$1.01 e 1.01", "1 dólar e 1 centavo e 1 ponto 01"),
    ("$0.125", "$0 ponto 1 2 5"),  # no amount the money rule reads, so the decimal rule does
])
def test_an_amount_of_money_keeps_its_reading_beside_the_number_rules(written, spoken):
    assert clean(written) == spoken


@pytest.mark.parametrize("text", [
    "$HOME", "echo $x", "o $ sozinho", "custa $ e pronto", "pague $$ x", "1,5", "A$5", "C$ 10", "x$5", "$9,000abc",
    "$1,234.567", "$1.234,567", "$1,23,456", "$1234,567", "20 €uros", "5USDT", "2 mil",
    "o R$", "R$ x", "USD", "a USD b", "USDA 5", "$1234567890123456",
])
def test_what_is_not_an_amount_of_money_is_left_alone(text):
    assert clean(text) == text


@pytest.mark.parametrize("written, spoken", [
    # dots the Portuguese way, and commas only where there are two or more, which no decimal can be
    ("10.000 usuários", "10000 usuários"), ("1,234,567", "1234567"), ("1.234.567", "1234567"), ("10.000", "10000"),
    ("9.000", "9000"), ("9.000 dólares", "9000 dólares"), ("1.234 kg", "1234 kg"),
    ("1,000,000,000", "1000000000"), ("são 10.000.", "são 10000."), ("(10.000)", "Abre parênteses, 10000, fecha parênteses"),
    ("10.000-20.000", "10000-20000"), ("de 1.000 a 2.000 pessoas", "de 1000 a 2000 pessoas"),
    ("999,999,999,999,999", "999999999999999"), ("1,234,567 downloads", "1234567 downloads"),
])
def test_a_thousands_separator_is_written_as_plain_digits(written, spoken):
    assert clean(written) == spoken


@pytest.mark.parametrize("text", [
    # the owner's report: "3,141" was read "três mil cento e quarenta e um", and in Portuguese it is "três vírgula um
    # quatro um". One comma between digits is a decimal, however many digits follow it, unless a currency says otherwise.
    "3,141", "10,000", "9,000", "10,000 usuários", "9,000 dólares", "1,234 kg", "são 10,000.",
    "10,000-20,000", "de 1,000 a 2,000 pessoas", "999,999", "pi é 3,141 e pronto",
])
def test_one_comma_between_digits_is_a_portuguese_decimal_and_is_left_as_written(text):
    assert clean(text) == text


def test_a_decimal_comma_is_left_as_written_inside_an_aside_too():
    assert clean("(10,000)") == "Abre parênteses, 10,000, fecha parênteses"


@pytest.mark.parametrize("written, spoken", [
    ("$3,141", "3141 dólares"), ("3,141 USD", "3141 dólares"), ("US$ 10,000", "10000 dólares"),
    ("$3,141 e 3,141", "3141 dólares e 3,141"),
])
def test_one_comma_is_a_thousands_separator_only_beside_a_currency(written, spoken):
    assert clean(written) == spoken


@pytest.mark.parametrize("text", [
    "0,125", "0,5", "2,5", "1,5", "v1,000", "abc10,000", "10,000abc", "1,23,456", "1,234.567", "1234,567", "01,000",
    "1,0000", "1,00", "9,999,999,999,999,999", "1,234,567,890,123,456", "1.234,56", "1,000,00", "1,000.000",
])
def test_what_is_not_a_thousands_separator_is_left_alone(text):
    assert clean(text) == text


@pytest.mark.parametrize("written, spoken", [
    # the owner's report: "um cinco segundos" and "dois cinco por cento"
    ("1.5 segundos", "1 ponto 5 segundos"), ("2.5%", "2 ponto 5%"), ("0.5", "0 ponto 5"), ("1.25", "1 ponto 25"),
    ("Python 3.12", "Python 3 ponto 12"), ("1.2.3", "1 ponto 2 ponto 3"), ("2.10.0", "2 ponto 10 ponto 0"),
    ("versão 3.12.", "versão 3 ponto 12."), ("1.0", "1 ponto 0"), ("2026.12", "2026 ponto 12"),
    # a decimal part that starts with zero is read digit by digit already; one of three or more digits is not
    ("1.05", "1 ponto 05"), ("0.05", "0 ponto 05"), ("3.14159", "3 ponto 1 4 1 5 9"), ("0.125", "0 ponto 1 2 5"),
    ("1.0625", "1 ponto 0 6 2 5"), ("1234.567", "1234 ponto 5 6 7"),
    # an address is said part by part, also when its four parts happen to be three digits each
    ("192.168.0.1", "192 ponto 168 ponto 0 ponto 1"), ("192.168.100.200", "192 ponto 168 ponto 100 ponto 200"),
    ("1.234.567.890", "1234567890"),  # not an address: a part above 255
    # thousands and then a decimal in the English style
    ("9,000.50", "9000 ponto 50"), ("1,234,567.5", "1234567 ponto 5"),
])
def test_a_decimal_dot_is_said_as_ponto(written, spoken):
    assert clean(written) == spoken


@pytest.mark.parametrize("text", [
    "2,5", "em 2026. Depois", "config.json", "v8.dev", "arquivo2.txt", "v1.5", "x1.5", "1.5x", "3.12.txt", "05.01",
    "01.5", "1.2.3a", "a1.2.3", "1.234,56", "1,234.567", "1.2,3", "1.2.3.4.5.6.7.8.9.0.1.2.3.4.5.6",
])
def test_what_is_not_a_decimal_dot_is_left_alone(text):
    assert clean(text) == text


@pytest.mark.parametrize("unit", ["$9,000 ", "$", "R$ 1.234,56 ", "1 ", "1,", "9 9 USD ", "$1" + "," * 3,
                                  "$" + "9" * 99_999, "9" * 99_996 + " USD", "$" + "9,000" * 20_000])
def test_a_line_of_100000_characters_of_money_is_cleaned_in_under_a_second(unit):
    line = (unit * (100_000 // len(unit) + 1))[:100_000]
    began = time.perf_counter()
    clean(line)
    assert time.perf_counter() - began < 1.0


@pytest.mark.parametrize("unit", ["10,000 ", "123,", "1.000.000 ", "1,", "1.5 ", "0.125 ", "1.", "192.168.0.1 ",
                                  "1.5x", "15:30 ", "15:30:45 PM ", "1:", "1:2", "12:00 p.m. ", "05/01/2027 ",
                                  "2026-12-23T15:30:00 ", "1/1/1", "1/", "1-", "2026-12-23-", "05.01.2027 "])
def test_a_line_of_100000_characters_of_numbers_is_cleaned_in_under_a_second(unit):
    line = (unit * (100_000 // len(unit) + 1))[:100_000]
    began = time.perf_counter()
    clean(line)
    assert time.perf_counter() - began < 1.0


def test_what_has_nothing_to_say_is_empty():
    assert clean("-----") == ""
    assert clean("=====") == ""
    assert clean("✅") == ""
    assert clean("") == ""


def test_zero_width_and_spacing():
    assert clean("a\u200bb\u00a0 c") == "ab c"


# -- an English passage ------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("written, spoken", [
    ("$9,000", "9000 dollars"), ("$1", "1 dollar"), ("$9,000.50", "9000 dollars and 50 cents"), ("$0.01", "1 cent"),
    ("$9k", "9 thousand dollars"), ("$2.5M", "2.5 million dollars"), ("$3 billion", "3 billion dollars"),
    ("€50", "50 euros"), ("50€", "50 euros"), ("£20", "20 pounds"), ("R$ 9.000,00", "9000 reais"),
    ("9,000 USD", "9000 dollars"), ("US$ 1,234,567", "1234567 dollars"),
])
def test_an_amount_of_money_in_an_english_passage_is_said_in_english(written, spoken):
    assert clean(written, "en") == spoken


@pytest.mark.parametrize("written, spoken", [
    ("$0", "0 dollars"), ("€1", "1 euro"), ("£1", "1 pound"), ("R$ 1,00", "1 real"), ("$1.01", "1 dollar and 1 cent"),
    ("£1.50", "1 pound and 50 pence"), ("£0.01", "1 penny"), ("€0.50", "50 cents"), ("R$ 0,50", "50 centavos"),
    ("$1M", "1 million dollars"), ("$2.50M", "2.5 million dollars"), ("$2.0M", "2 million dollars"),
    ("$1k", "1 thousand dollars"), ("R$ 2,5 milhões", "2.5 million reais"), ("$2T", "2 trillion dollars"),
    ("$1,500M", "1500 million dollars"), ("$1,000,000", "1000000 dollars"), ("**$9,000**", "9000 dollars"),
    ("It costs $5-$10 today.", "It costs 5 dollars-10 dollars today."),
])
def test_the_other_amounts_of_an_english_passage_take_the_same_words(written, spoken):
    assert clean(written, "en") == spoken


@pytest.mark.parametrize("text", ["$1,23,456", "A$5", "C$ 10", "$HOME", "$1,234.567", "5USDT", "$9,000abc"])
def test_what_is_not_an_amount_of_money_is_left_alone_in_english_too(text):
    assert clean(text, "en") == text


@pytest.mark.parametrize("written, spoken", [
    ("12/25/2026", "December 25, 2026"),
    ("25/12/2026", "December 25, 2026"),  # day first only because month first is no real date
    ("05/01/2027", "May 1, 2027"), ("2026-12-25", "December 25, 2026"), ("2026/12/25", "December 25, 2026"),
    ("25.12.2026", "December 25, 2026"),
    ("2026-12-23 15:30", "December 23, 2026 at 15:30"), ("2026-12-23T15:30:45", "December 23, 2026 at 15:30:45"),
    ("12/25/2026 3:30 PM", "December 25, 2026 at 3:30 PM"),
    ("2026-12-23 25:00", "December 23, 2026 25:00"),  # no time of day, so only the date is said
    ("It shipped on 2026-12-23. Then", "It shipped on December 23, 2026. Then"),
])
def test_a_date_in_an_english_passage_is_said_month_first_with_its_name(written, spoken):
    assert clean(written, "en") == spoken


@pytest.mark.parametrize("text", ["31/31/2026", "2026-12-23-design.md", "24/7", "05/01", "29/02/2027", "2026-13-01"])
def test_what_only_looks_like_a_date_is_left_alone_in_english_too(text):
    assert clean(text, "en") == text


def test_the_rules_that_write_portuguese_words_do_not_run_on_an_english_passage():
    assert clean("It is 15h30 and 10.000 users, 2 GB", "en") == "It is 15h30 and 10.000 users, 2 GB"
    assert clean("At 15:30 it took 1.5 seconds and 3,141 tries", "en") == "At 15:30 it took 1.5 seconds and 3,141 tries"


def test_the_steps_that_take_things_out_run_on_an_english_passage():
    assert clean("Done ✅ and **bold** and `code` 🎉", "en") == "Done and bold and code"
    assert clean("A → B => C", "en") == "A, B, C"
    assert clean("## Heading", "en") == "Heading"
    assert clean("see https://www.example.com/a/b now", "en") == "see link example.com now"
    assert clean("-----", "en") == ""
    assert clean("The reader – which runs on the card – got fast.", "en") == (
        "The reader, which runs on the card, got fast.")


def test_a_realistic_english_paragraph_is_cleaned_whole():
    written = ("**Release notes** ✅ — The update ships on 12/25/2026 3:30 PM and costs $9,000.50 "
               "(about €8,500) per seat; see https://www.example.com/notes → the team said "
               '"we will not raise the price again" at 15:30.')
    assert clean(written, "en") == (
        "Release notes — The update ships on December 25, 2026 at 3:30 PM and costs 9000 dollars and 50 cents, "
        "open parenthesis, about 8500 euros, close parenthesis, per seat; see link example.com, the team said, quote, "
        "we will not raise the price again, end quote, at 15:30.")


def test_the_language_is_portuguese_when_none_is_given():
    assert clean("$9,000 em 12/25/2026 (nota)") == clean("$9,000 em 12/25/2026 (nota)", "pt") == (
        "9000 dólares em 25 de dezembro de 2026, abre parênteses, nota, fecha parênteses")


@pytest.mark.parametrize("unit", ["$9,000 ", "R$ 1.234,56 ", "$" + "9,000" * 20_000, "9" * 99_996 + " USD",
                                  "05/01/2027 ", "2026-12-23T15:30:00 ", "1/1/1", "2026-12-23-", '"a b c d" ', "(a "])
def test_a_line_of_100000_characters_of_an_english_passage_is_cleaned_in_under_a_second(unit):
    line = (unit * (100_000 // len(unit) + 1))[:100_000]
    began = time.perf_counter()
    clean(line, "en")
    assert time.perf_counter() - began < 1.0

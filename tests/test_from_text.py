"""Pins the Blocks read from plain text and from what a terminal shows: markdown, real line breaks, the wrapping a
terminal adds, box tables, Windows line endings, and the same answer read from HTML and from text."""

from sloth.blocks import Block, Kind
from sloth.structure.from_html import blocks_from_html
from sloth.structure.from_text import blocks_from_text

B = Block
K = Kind


def test_windows_line_endings_are_line_breaks():
    # What the Windows clipboard really gives for plain text.
    assert blocks_from_text("Abra o arquivo\r\nTroque a velocidade\r\n\r\n- um\r\n- dois\r\n") == [
        B(K.PARAGRAPH, "Abra o arquivo\nTroque a velocidade"), B(K.ITEM, "um"), B(K.ITEM, "dois")]


def test_markdown_answer():
    text = ("## Como configurar\n\nFaça três coisas:\n\n- Abra\n- Troque:\n  - 1,2\n  - 1,5\n- Salve\n\n"
            "1. Feche\n2. Abra\n\n```python\ndef f():\n    return 1\n```\n\n| Motor | Velocidade |\n|---|---|\n| Placa | 17x |\n")
    assert blocks_from_text(text) == [
        B(K.HEADING, "Como configurar", level=2), B(K.PARAGRAPH, "Faça três coisas:"),
        B(K.ITEM, "Abra"), B(K.ITEM, "Troque:"), B(K.ITEM, "1,2", level=1), B(K.ITEM, "1,5", level=1), B(K.ITEM, "Salve"),
        B(K.ITEM, "Feche", number=1), B(K.ITEM, "Abra", number=2), B(K.CODE, "def f():\n    return 1"),
        B(K.ROW, cells=("Motor", "Velocidade")), B(K.ROW, cells=("Placa", "17x"))]


def test_real_line_breaks_stay():
    assert blocks_from_text("Abra o arquivo\nTroque a velocidade\nSalve") == [B(K.PARAGRAPH, "Abra o arquivo\nTroque a velocidade\nSalve")]


def test_terminal_wrapping_is_joined():
    # wrapped at 60 columns with the two-space indent a terminal assistant prints
    text = ("  O leitor usa a placa de vídeo para preparar a fala e deixa o\n"
            "  processador livre para o resto do trabalho que você faz no\n"
            "  computador.\n\n  Fim.")
    assert blocks_from_text(text) == [
        B(K.PARAGRAPH, "O leitor usa a placa de vídeo para preparar a fala e deixa o processador livre "
                       "para o resto do trabalho que você faz no computador."), B(K.PARAGRAPH, "Fim.")]


def test_wrapped_list_item_continues_the_item():
    text = ("- Abra o arquivo de configuração que fica na sua pasta de\n"
            "  usuário e troque a velocidade\n- Salve")
    assert blocks_from_text(text) == [
        B(K.ITEM, "Abra o arquivo de configuração que fica na sua pasta de usuário e troque a velocidade"), B(K.ITEM, "Salve")]


def test_terminal_bullets_box_table_and_quote():
    text = "● Pronto\n> citado\n┌─────┬────┐\n│ a   │ b  │\n├─────┼────┤\n│ c   │ d  │\n└─────┴────┘"
    assert blocks_from_text(text) == [B(K.ITEM, "Pronto"), B(K.PARAGRAPH, "citado"),
                                      B(K.ROW, cells=("a", "b")), B(K.ROW, cells=("c", "d"))]


def test_unclosed_fence_and_empty_text():
    assert blocks_from_text("```\nx = 1") == [B(K.CODE, "x = 1")]
    assert blocks_from_text("") == [] and blocks_from_text(" \n\n ") == []


def test_same_answer_from_browser_and_terminal_gives_the_same_blocks():
    # one table of (text, level, number) rows, written once as HTML and once as markdown
    rows = [("Abra", 0, 1), ("Troque:", 0, 2), ("1,2", 1, None), ("1,5", 1, None), ("Salve", 0, 3)]
    html, markdown, depth = "<ol>", [], 0
    for index, (text, level, number) in enumerate(rows):
        if level > depth:
            html += "<ul>"
        elif level < depth:
            html += "</li></ul></li>"
        elif index:
            html += "</li>"
        html += f"<li>{text}"
        depth = level
        markdown.append("   " * level + (f"{number}. " if number else "- ") + text)
    html += "</li>" + "</ul></li>" * depth + "</ol>"
    expected = [B(K.ITEM, text, level=level, number=number) for text, level, number in rows]
    assert blocks_from_html(html) == expected
    assert blocks_from_text("\n".join(markdown)) == expected

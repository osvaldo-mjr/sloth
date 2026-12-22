"""Pins the Blocks read from the HTML a browser copies: headings, paragraphs, lists, tables, code, the clipboard's
`HTML Format` header and its offsets, and the block elements of ordinary web pages."""

import pytest

from sloth.blocks import Block, Kind
from sloth.structure.from_html import blocks_from_html

B = Block
K = Kind


def clipboard_payload(fragment: str, before: str = "", after: str = "") -> bytes:
    head = "<html><body>" + before + "<!--StartFragment-->"
    tail = "<!--EndFragment-->" + after + "</body></html>"
    template = "Version:0.9\r\nStartHTML:{:010d}\r\nEndHTML:{:010d}\r\nStartFragment:{:010d}\r\nEndFragment:{:010d}\r\n"
    header_len = len(template.format(0, 0, 0, 0).encode())
    start_html = header_len
    start_fragment = start_html + len(head.encode())
    end_fragment = start_fragment + len(fragment.encode())
    end_html = end_fragment + len(tail.encode())
    header = template.format(start_html, end_html, start_fragment, end_fragment)
    return (header + head + fragment + tail).encode()


def test_heading_paragraph_and_inline_markup():
    html = '<h2>Como configurar</h2><p>Use <strong>1,7 GB</strong> e <code>npm run lan</code>.</p>'
    assert blocks_from_html(html) == [B(K.HEADING, "Como configurar", level=2),
                                      B(K.PARAGRAPH, "Use 1,7 GB e npm run lan.")]


def test_nested_and_ordered_lists():
    html = ('<ul><li>Abra</li><li>Troque:<ul><li>1,2</li><li>1,5</li></ul></li><li>Salve</li></ul>'
            '<ol start="3"><li>Feche</li><li>Abra</li></ol>')
    assert blocks_from_html(html) == [
        B(K.ITEM, "Abra"), B(K.ITEM, "Troque:"), B(K.ITEM, "1,2", level=1), B(K.ITEM, "1,5", level=1),
        B(K.ITEM, "Salve"), B(K.ITEM, "Feche", number=3), B(K.ITEM, "Abra", number=4)]


def test_code_block_table_and_line_break():
    html = ('<pre><code class="language-python">def f():\n    return 1</code></pre>'
            '<table><thead><tr><th>Motor</th><th>Velocidade</th></tr></thead>'
            '<tbody><tr><td>Placa</td><td>17x</td></tr></tbody></table><p>um<br>dois</p>')
    assert blocks_from_html(html) == [B(K.CODE, "def f():\n    return 1"),
        B(K.ROW, cells=("Motor", "Velocidade")), B(K.ROW, cells=("Placa", "17x")), B(K.PARAGRAPH, "um\ndois")]


def test_clipboard_payload_is_cut_at_its_byte_offsets():
    fragment = '<p>ação <b>já</b></p>'
    assert blocks_from_html(clipboard_payload(fragment, before='<p>fora</p>', after='<p>fora</p>')) == [B(K.PARAGRAPH, "ação já")]


def test_script_style_and_empty_blocks_are_dropped():
    assert blocks_from_html('<style>p{}</style><script>x()</script><p> </p><div>fica</div>') == [B(K.PARAGRAPH, "fica")]


def test_whitespace_and_entities():
    assert blocks_from_html('<p>a&nbsp;b\n   c &amp; d</p>') == [B(K.PARAGRAPH, "a b c & d")]


def test_paragraphs_inside_a_list_item_belong_to_the_item():
    html = '<ol><li><p>Abra</p><p>e espere</p><ul><li><p>fundo</p></li></ul></li><li><p>Feche</p></li></ol>'
    assert blocks_from_html(html) == [B(K.ITEM, "Abra\ne espere", number=1), B(K.ITEM, "fundo", level=1), B(K.ITEM, "Feche", number=2)]


def test_nothing_in_nothing_out():
    assert blocks_from_html("") == [] and blocks_from_html(b"") == []


def test_list_items_whose_closing_tags_are_omitted():
    assert blocks_from_html('<ul><li>a<li>b</ul><p>depois</p>') == [B(K.ITEM, "a"), B(K.ITEM, "b"), B(K.PARAGRAPH, "depois")]
    assert blocks_from_html('<ul><li>a<ul><li>b<li>c</ul><li>d</ul><p>depois</p>') == [
        B(K.ITEM, "a"), B(K.ITEM, "b", level=1), B(K.ITEM, "c", level=1), B(K.ITEM, "d"), B(K.PARAGRAPH, "depois")]


def test_a_buttons_label_is_interface_and_is_dropped():
    html = '<div><div>python</div><button>Copy</button><pre><code>x=1</code></pre></div>'
    assert blocks_from_html(html) == [B(K.PARAGRAPH, "python"), B(K.CODE, "x=1")]


def test_the_block_elements_of_a_web_page_end_a_paragraph():
    assert blocks_from_html("<header>Topo</header><main>Meio</main><footer>Fim</footer>") == [
        B(K.PARAGRAPH, "Topo"), B(K.PARAGRAPH, "Meio"), B(K.PARAGRAPH, "Fim")]
    assert blocks_from_html("<header>Topo</header>\n<main>Meio</main>\n<footer>Fim</footer>") == [
        B(K.PARAGRAPH, "Topo"), B(K.PARAGRAPH, "Meio"), B(K.PARAGRAPH, "Fim")]


@pytest.mark.parametrize("tag", ["div", "section", "article", "header", "footer", "main", "aside", "nav", "dl", "dt",
                                 "dd", "figure", "figcaption", "address", "details", "summary", "form", "fieldset"])
def test_each_block_element_is_a_boundary(tag):
    assert blocks_from_html(f"antes<{tag}>dentro</{tag}>depois") == [
        B(K.PARAGRAPH, "antes"), B(K.PARAGRAPH, "dentro"), B(K.PARAGRAPH, "depois")]


def test_a_definition_list_reads_term_then_definition():
    assert blocks_from_html("<dl><dt>RAM</dt><dd>memória</dd><dt>GPU</dt><dd>placa</dd></dl>") == [
        B(K.PARAGRAPH, "RAM"), B(K.PARAGRAPH, "memória"), B(K.PARAGRAPH, "GPU"), B(K.PARAGRAPH, "placa")]


def test_a_block_element_inside_an_item_is_a_line_of_the_item():
    assert blocks_from_html("<ul><li><div>Abra</div><div>e espere</div></li></ul>") == [B(K.ITEM, "Abra\ne espere")]


def test_items_with_no_list_around_them_are_items_at_level_0():
    assert blocks_from_html("<li>a</li><li>b</li>") == [B(K.ITEM, "a"), B(K.ITEM, "b")]
    assert blocks_from_html("<li>a<ul><li>b</li></ul></li><li>c</li><p>depois</p>") == [
        B(K.ITEM, "a"), B(K.ITEM, "b", level=1), B(K.ITEM, "c"), B(K.PARAGRAPH, "depois")]
    assert blocks_from_html("<li>a</li><p>meio</p><ul><li>b</li></ul>") == [
        B(K.ITEM, "a"), B(K.PARAGRAPH, "meio"), B(K.ITEM, "b")]


def test_a_payload_whose_offsets_cannot_be_used_does_not_read_its_header():
    payload = clipboard_payload("<p>só isto</p>")
    broken = payload.replace(b"EndFragment:", b"EndFragment:9")  # an offset past the end
    assert blocks_from_html(broken) == [B(K.PARAGRAPH, "só isto")]  # the markers still find the fragment
    unmarked = broken.replace(b"<!--StartFragment-->", b"").replace(b"<!--EndFragment-->", b"")
    assert blocks_from_html(unmarked) == [B(K.PARAGRAPH, "só isto")]  # and without them, never Version:0.9 ...


def test_a_payload_with_crlf_inside_its_html():
    fragment = "<p>um\r\ndois</p>\r\n<ul>\r\n<li>três</li>\r\n</ul>"
    assert blocks_from_html(clipboard_payload(fragment)) == [B(K.PARAGRAPH, "um dois"), B(K.ITEM, "três")]


@pytest.mark.parametrize("value", ["pre-wrap", "pre", "pre-line", "break-spaces", "PRE-WRAP"])
def test_a_newline_is_a_line_break_where_the_style_keeps_newlines(value):
    html = f'<p style="margin: 0; white-space: {value};">Pergunta?\na) primeira\nb) segunda</p>'
    assert blocks_from_html(html) == [B(K.PARAGRAPH, "Pergunta?\na) primeira\nb) segunda")]


def test_a_newline_at_the_edges_of_a_kept_text_makes_no_empty_line():
    html = '<p style="white-space: pre-wrap">\nPergunta?\n\na) primeira\r\nb) segunda\n</p><p>depois</p>'
    assert blocks_from_html(html) == [B(K.PARAGRAPH, "Pergunta?\na) primeira\nb) segunda"), B(K.PARAGRAPH, "depois")]


def test_the_kept_newlines_are_inherited_until_an_element_sets_them_otherwise():
    html = ('<div style="white-space: pre-wrap"><span>um\ndois</span><p style="white-space: normal">três\nquatro</p>'
            '<p><b>cinco</b>\nseis</p></div><p>sete\noito</p>')
    assert blocks_from_html(html) == [B(K.PARAGRAPH, "um\ndois"), B(K.PARAGRAPH, "três quatro"),
                                      B(K.PARAGRAPH, "cinco\nseis"), B(K.PARAGRAPH, "sete oito")]
    assert blocks_from_html('<p style="white-space: pre-wrap">a<span style="white-space: nowrap">b\nc</span>\nd</p>') == [
        B(K.PARAGRAPH, "ab c\nd")]


def test_kept_newlines_inside_a_list_item_are_lines_of_the_item():
    html = '<ol><li><p style="white-space: pre-wrap;">Qual?\na) um\nb) dois</p></li></ol><p>Fim</p>'
    assert blocks_from_html(html) == [B(K.ITEM, "Qual?\na) um\nb) dois", number=1), B(K.PARAGRAPH, "Fim")]


def test_kept_newlines_end_with_their_element_even_after_void_and_unclosed_tags():
    html = '<div style="white-space: pre-wrap">a<br>b<img src="x.png">\nc<ul><li>d\ne</ul></div><p>f\ng</p>'
    assert blocks_from_html(html) == [B(K.PARAGRAPH, "a\nb\nc"), B(K.ITEM, "d\ne"), B(K.PARAGRAPH, "f g")]


def test_a_style_that_only_mentions_white_space_elsewhere_changes_nothing():
    assert blocks_from_html('<p style="--white-space: pre; x-white-space: pre">a\nb</p>') == [B(K.PARAGRAPH, "a b")]
    assert blocks_from_html('<pre style="white-space: pre-wrap">x = 1\ny = 2</pre>') == [B(K.CODE, "x = 1\ny = 2")]

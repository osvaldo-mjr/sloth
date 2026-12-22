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

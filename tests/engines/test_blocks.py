"""Blocks of a model's answer as regions, and a block of HTML as lines (``linecaster.engines.blocks``)."""
from linecaster.engines.blocks import Block, add_blocks, html_lines
from linecaster.engines.chat import text_transcription


def test_a_block_of_html_is_read_as_lines_of_text():
    lines, formats, level = html_lines("<p>TABLE I.<br/>MEDIAN  AGES <i>of</i> <b><i>men</i></b> &amp; Co.</p><p>next</p>")
    assert lines == ["TABLE I.", "MEDIAN AGES of men & Co.", "next"] and level is None
    assert [(f.charspan, f.italic, f.bold) for f in formats[1]] == [([12, 14], True, False), ([15, 18], True, True)]
    assert formats[0] == [] and formats[2] == []


def test_headings_scripts_lists_rows_and_math():
    lines, formats, level = html_lines("<h2>DARWIN.<sup>1</sup></h2>")
    assert (lines, level, formats[0][0].script, formats[0][0].charspan) == (["DARWIN.1"], 2, "super", [7, 8])
    assert html_lines("<ul><li>one</li><li>two</li></ul>")[0] == ["one", "two"]
    assert html_lines("<table><tr><td>a <i>b</i></td><td>c</td></tr><tr><td></td><td>128</td></tr></table>")[0] == [
        "a b c", "128"]
    assert html_lines('x <math>\\frac{1}{3}</math> y')[0] == ["x $\\frac{1}{3}$ y"]
    assert html_lines('<math display="block">u=0</math>')[0] == ["$$u=0$$"]
    assert html_lines("<p>a</p><hr/><p>b</p>")[0] == ["a", "b"]
    assert html_lines("96")[0] == ["96"] and html_lines("")[0] == []


def test_blocks_become_regions_with_estimated_line_boxes():
    t = text_transcription("raw")
    t.lines.clear()
    t.orders.clear()
    add_blocks(t, 0, 0, [
        Block("", None, None, ["", "before", ""]),
        Block("Head", "heading", [0, 0, 100, 10], ["## A heading"]),
        Block("Text", "paragraph", [0, 10, 100, 30], ["", "one", "two", ""]),
        Block("Fig", "picture", [0, 30, 100, 60], description=("description", "a bird", "text")),
        Block("Odd", None, [0, 60, 100, 70], ["x"]),
    ], "model", scale=100)
    assert [(r.id, r.label, t.role(r.id)) for r in t.regions] == [
        ("head_1", "Head", "heading"), ("text_2", "Text", "paragraph"), ("fig_3", "Fig", "picture"),
        ("odd_4", "Odd", "other")]
    assert [(ln.id, ln.region, ln.reading.text, ln.box) for ln in t.lines] == [
        ("unplaced_0_l0", None, "before", None), ("head_1_l0", "head_1", "A heading", [0, 0.0, 100, 10.0]),
        ("text_2_l0", "text_2", "one", [0, 10.0, 100, 10.0]), ("text_2_l1", "text_2", "two", [0, 20.0, 100, 10.0]),
        ("odd_4_l0", "odd_4", "x", [0, 60.0, 100, 10.0])]
    assert t.heading_level("head_1") == 2 and t.lines[1].model__estimated is True
    assert [(d.target, d.text) for d in t.descriptions] == [("fig_3", "a bird")]
    assert t.model__grounding == {"blocks": 4, "unknown": ["Odd"], "malformed": [], "generated": 1, "unplaced": 1,
                                  "missing": False, "truncated": False, "coordinates": "0-100"}
    assert t.text == "before\nA heading\none\ntwo\nx"

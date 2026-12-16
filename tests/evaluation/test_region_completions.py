"""Tables and formulas a model wrote that the transcription holds only as text: a region reader stores each region's
completion as it is (an OTSL table, a display formula in delimiters), and a model that marks only its pictures leaves
its Markdown outside every region. The element rule (``linecaster.evaluation.elements``), the OmniDocBench export
(``prediction_markdown``) and the ``markup`` normalization read them as what they are. Fixtures in the shape of real
completions, their text written for the tests."""
from __future__ import annotations

from linecaster.data import Annotator, Source, Transcription
from linecaster.evaluation.elements import elements
from linecaster.evaluation.omnidocbench import prediction_markdown

OTSL = ("<otsl><fcel>Year<fcel>Place<fcel>Count<nl><fcel>1901<fcel>North<fcel>12<nl><fcel>1902<fcel>South<fcel>14<nl>"
        "<fcel>1903<fcel>East<fcel>9<nl></otsl>")
FORMULA = "\\[\n\\frac{G_{n}}{G_{y}}=1-c(n-y)\n\\]"


def regions(*blocks) -> Transcription:
    """A page of regions (role, completion), one line each, as a region reader writes it."""
    t = Transcription(source=Source(image_width=1000, image_height=1000))
    a = t.add_annotator(Annotator(step="recognition", name="test"))
    for k, (role, text) in enumerate(blocks):
        t.add_region(a, f"r{k}", [0, 100 * k, 1000, 90], role=role)
        t.add_line(a, f"r{k}_l0", region=f"r{k}", text=text)
    t.add_order(a, [r.id for r in t.regions], [ln.id for ln in t.lines])
    return t


def test_an_otsl_completion_is_a_table_and_a_formula_completion_a_formula():
    t = regions(("paragraph", "The values were these:"), ("table", OTSL), ("formula", FORMULA),
                ("paragraph", "$$a+b=c, \\tag{88}$$"))
    els = elements(t, tables="all")
    assert [e.kind for e in els] == ["text", "table", "formula", "formula"]
    table = els[1].table
    assert (table.num_rows, table.num_cols) == (4, 3) and els[1].content.splitlines()[1] == "1901 North 12"
    assert els[2].content == "\\frac{G_{n}}{G_{y}}=1-c(n-y)" and els[3].content == "a+b=c,"   # no equation number


def test_text_with_a_formula_inside_stays_text():
    t = regions(("paragraph", "the interval $\\delta t$ have configurations"), ("paragraph", "$5 and $6 were paid"))
    assert [e.kind for e in elements(t)] == ["text", "text"]


def test_lines_outside_the_regions_are_read_as_markdown():
    """A page whose model marked a picture (a region) and wrote the rest as Markdown, outside any region."""
    t = Transcription(source=Source(image_width=1000, image_height=1000))
    a = t.add_annotator(Annotator(step="recognition", name="test"))
    t.add_region(a, "picture_0", [0, 0, 1000, 200], role="picture")
    for k, s in enumerate(["The prizes were awarded as follows:", "",
                           "<table border=1><tr><td></td><td>ONE.</td></tr><tr><td>1901.</td><td>Able.</td></tr></table>",
                           "", "$$x^{2}+y^{2}=r^{2}$$", "", "And so on."]):
        t.add_line(a, f"l{k}", text=s)
    t.add_order(a, ["picture_0"], [ln.id for ln in t.lines])
    assert [e.kind for e in elements(t, tables="all")] == ["text", "table", "formula", "text"]


def test_the_export_writes_an_otsl_completion_as_an_html_table():
    md = prediction_markdown(regions(("table", OTSL)), tables="all")
    assert md.startswith("<table>") and "<td>North</td>" in md and "fcel" not in md


def test_the_markup_normalization_removes_otsl_tokens():
    from linecaster.catalog.registry import catalog

    lane = catalog().strategy("alnum", use="comparison")
    assert lane.text("<otsl><fcel>Year<fcel>Place<nl><ecel><fcel>North<nl></otsl>").split() == ["year", "place",
                                                                                              "north"]

"""An HTML edition with page breaks read into pages (``linecaster.formats.edition``) and the ``page_break``
decision, on fixtures written for these tests."""
import pytest

from linecaster.conventions import ConventionsDoc, resolve
from linecaster.conventions.decisions import PageBreak, make
from linecaster.evaluation.render import text
from linecaster.catalog.registry import catalog
from linecaster.formats.edition import read_edition

ENTRY = ConventionsDoc.model_validate({
    "schema": "linecaster.conventions", "id": "example", "format": "html", "description": "test conventions",
    "rules": [
        {"id": "page-numbers", "match": {"kind": "tree", "css": "span.pagenum"}, "decision": "page_break",
         "params": {"extract": r"^\[?(?:Pg\s*)?(.*?)\]?$"}, "why": "the print's page numbers"},
        {"id": "page-anchors", "match": {"kind": "tree", "css": "a[id^=page]"}, "decision": "page_break",
         "params": {"attr": "id", "extract": r"^page_?(\d+)$"}, "why": "an anchor where a page began"},
        {"id": "notes", "match": {"kind": "tree", "css": "div.footnote"}, "decision": "note", "why": "a footnote"},
        {"id": "editors", "match": {"kind": "tree", "css": "div.tn"}, "decision": "remove",
         "params": {"reason": "editorial", "keep_text": True}, "why": "the editors' note"}]})
CONVENTIONS = resolve("example", {"example": ENTRY}.__getitem__)

BOOK = """<html><body>
<div class="tn"><p>Editors' note: errors corrected.</p></div>
<h1>A Title</h1>
<p>Front matter before any page number.</p>
<p><span class="pagenum">[Pg 1]</span>The first page begins here and
the paragraph runs on <span class="pagenum">[Pg 2]</span>onto the second page.</p>
<div class="footnote"><p>A note of the second page.</p></div>
<p>A paragraph on page two.</p>
<a id="page3"></a>
<p>Page three, marked by an anchor only.</p>
<a id="pageant"></a>
<p>An anchor that is no page break.</p>
<p><span class="pagenum">[Pg 4]</span></p>
<p><span class="pagenum"><a id="page5"></a></span>A page whose number is the anchor's.</p>
</body></html>"""


def test_the_decision_takes_a_label_from_text_or_attribute():
    assert make("page_break", {}) == PageBreak()
    with pytest.raises(ValueError):
        make("page_break", {"extract": "no group"})


def test_an_edition_is_cut_into_its_pages_at_the_page_breaks():
    e = read_edition(BOOK, CONVENTIONS, item_id="book")
    # an element without a label is no page break, and an anchor inside it may be one
    assert e.labels == [None, "1", "2", "3", "4", "5"]
    assert e.breaks == 5
    assert [p.page_id for p in e.pages][:2] == ["book-0000", "book-0001"]
    pages = [p.transcriptions["edition"] for p in e.pages]
    assert pages[0].text == "A Title\nFront matter before any page number."
    assert pages[1].text == "The first page begins here and the paragraph runs on"
    # the paragraph divided by the page break: one region on each page, its rest on the second
    assert pages[2].text.splitlines()[0] == "onto the second page."
    assert "A note of the second page." in pages[2].text
    assert pages[3].text == "Page three, marked by an anchor only.\nAn anchor that is no page break."
    assert pages[4].text == ""
    assert pages[5].text == "A page whose number is the anchor's."
    assert not any("" in (ln.reading.text or "") for t in pages for ln in t.lines)


def test_each_page_keeps_its_roles_and_the_conventions():
    e = read_edition(BOOK, CONVENTIONS)
    second = e.pages[2].transcriptions["edition"]
    roles = {second.role(r.id) for r in second.regions}
    assert {"paragraph", "footnote"} <= roles
    rules = next(a for a in second.annotators if a.conventions)
    assert rules.conventions == "example" and rules.conventions_sha256 == CONVENTIONS.sha256
    assert second.source.format == "html" and second.source.sha256
    # the editors' note is read but in no text; the running text leaves the footnote out
    first = e.pages[0].transcriptions["edition"]
    assert "Editors' note" not in first.text
    policy = catalog().policy("running-text")
    assert "A note" not in text(second, ("body",), policy)


def test_without_conventions_a_page_break_is_no_text_and_the_edition_one_page():
    e = read_edition(BOOK)
    assert len(e.pages) == 1 and e.breaks == 0
    assert "[Pg" in e.pages[0].transcriptions["edition"].text      # no convention: the number is text


def test_read_as_one_page_a_page_break_prints_nothing():
    from lxml import html

    from linecaster.data import Annotator, Transcription
    from linecaster.formats.html import HtmlConverter

    t = Transcription()
    people = t.add_annotator(Annotator(kind="file", step="transcription", name="html"))
    HtmlConverter(CONVENTIONS).read(html.fromstring(BOOK), t, people, people)
    assert "[Pg" not in t.text and "" not in t.text
    assert "The first page begins here and the paragraph runs on onto the second page." in t.text


def test_the_catalog_entries_read_an_edition():
    """The conventions entries for an edition's distributor and producer, on a fixture in their markup (classes and
    ids only)."""
    book = """<html><body><section class="pg-boilerplate" id="pg-header"><p>The licence.</p></section>
    <h2>I<span class="totoc"><a href="#toc">ToC</a></span></h2>
    <p><span class="pagenum"><a id="Page_7">[Pg 7]</a></span>Words of the seventh page<a id="FNanchor_1"
    href="#Footnote_1" class="fnanchor">[1]</a> go on.</p>
    <div class="footnote"><p><a id="Footnote_1" href="#FNanchor_1" class="label">[1]</a> The note.</p></div>
    <p><span class="pagenum"><a id="Page_8">[Pg 8]</a></span>The eighth.<span class="sidenote">Margin.</span></p>
    <div class="transnote"><p>Transcriber's Note: typographical errors corrected.</p></div>
    <section class="pg-boilerplate" id="pg-footer"><p>The licence in full.</p></section></body></html>"""
    e = read_edition(book, "distributed-proofreaders")
    assert e.labels == [None, "7", "8"]
    policy = catalog().policy("running-text")
    texts = [text(p.transcriptions["edition"], ("body",), policy) for p in e.pages]
    assert texts == ["I", "Words of the seventh page go on.", "The eighth."]

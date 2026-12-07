"""The recomposition engine (``paragraphs.unicode.v1``): every decision recorded with its reason, every threshold
an option, continuations across regions and pages (a page number between them keeps a paragraph open), and the
text-only fallback. It makes paragraphs and changes no text: the division marks are a strategy's
(``unicode-marks+flow`` below writes the text as the 0.9 recomposition did)."""
import pytest

from conftest import line, page_with, region
from linecaster.data import Annotator, Transcription
from linecaster.engines import UnicodeParagraphsEngine


def column(rid, rows, order=0, x=100, y=100, width=800, indents=(), short=(), gaps=(), label="text"):
    """A text region of ``rows`` 20 high every 30: rows in ``indents`` indented by 40, rows in ``short`` ending
    300 short of the margin, a blank row's height before the rows in ``gaps``."""
    lines, top = [], y
    for k, text in enumerate(rows):
        top += 30 if k in gaps else 0
        x0 = x + (40 if k in indents else 0)
        x1 = x + width - (300 if k in short else 0)
        lines.append(line(rid, k, x0, top, x1 - x0, 20, text))
        top += 30
    return region(rid, label, x, y, width, top - y, order), lines


def recompose(*regions_lines, **options):
    regions = [r for r, _ in regions_lines]
    lines = [ln for _, ls in regions_lines for ln in ls]
    (t,) = UnicodeParagraphsEngine(**options)([page_with(regions, lines)])
    return t


def decisions(p):
    return [(d.kind, d.reason, d.row) for d in p.decisions]


def written(t, strategy="unicode-marks+flow") -> list[str]:
    """The page's blocks written by ``strategy`` from its literal document."""
    from linecaster.document import build_document
    from linecaster.document.strategy import apply

    return [b.text for b in apply(build_document(t), strategy).blocks]


# --------------------------------------------------------------------------------------------- decisions

def test_division_marks_are_left_to_the_strategy():
    t = recompose(column("text_0", ["Die Untersuchung der Ab-", "lagerungen zeigt den Nord-", "Ostsee-", "Raum in",
                                    "den Jahren um-", "1914 und die Fluss-", "- und Bachläufe des Kanton-",
                                    "Bern mit der Nord-", "see und der Nord-See zu-", "sammen."]))
    (p,) = t.paragraphs
    assert decisions(p) == [] and len(p.rows) == 10                       # no decision on a mark: rows only
    (text,) = written(t)
    assert text.startswith("Die Untersuchung der Ablagerungen zeigt den Nord-Ostsee-Raum in den Jahren um-1914")
    assert "der Nord-see und der Nord-See zusammen." in text           # the document has Nord-See, not Nordsee
    assert written(t, "flow")[0].startswith("Die Untersuchung der Ab-lagerungen")    # flow alone guesses nothing
    m = t.annotators[-1].measurements
    assert (m["paragraphs"], m["continuations"]) == (1, 0) and "marks_removed" not in m
    assert (p.annotator, p.parts, p.region) == (len(t.annotators) - 1, ["text_0"], "text_0")


def test_a_hebrew_mark_before_latin_is_a_script_change():
    t = recompose(column("text_0", ["שלו-", "teil und mehr"]))
    assert written(t) == ["שלו-teil und mehr"]                         # kept: no space after it


def test_paragraph_breaks_with_their_reasons():
    rows = ["A first paragraph runs on", "to the end of the column.", "An indented one starts here", "and ends.",
            "After a gap a third one", "runs to the end of the line", "and stops short.", "A fourth one starts flush."]
    t = recompose(column("text_0", rows, indents={2}, gaps={4}, short={6}))
    assert [x.split()[:2] for x in written(t)] == [["A", "first"], ["An", "indented"], ["After", "a"], ["A", "fourth"]]
    assert [decisions(p) for p in t.paragraphs] == [[], [("paragraph_break", "indent", 0)],
                                                    [("paragraph_break", "gap", 0)],
                                                    [("paragraph_break", "short_row", 0)]]


def test_a_paragraph_continues_into_the_next_region():
    a = column("text_0", ["The nest is built of dead", "grasses and bents, and the lin-"])
    b = column("text_1", ["ing of finer stuff.", "A new sentence."], order=1, y=400)
    t = recompose(a, b)
    first, second = t.paragraphs
    assert decisions(first) == [("continuation", "division_mark", 1)] and decisions(second) == []
    assert written(t) == ["The nest is built of dead grasses and bents, and the lining of finer stuff. A new sentence."]
    assert written(t, "literal") == ["The nest is built of dead\ngrasses and bents, and the lin-\ning of finer stuff.\n"
                                     "A new sentence."]
    assert t.link("text_0_p0", "runs_into") == "text_1_p0" and t.link("text_1_p0", "continues") == "text_0_p0"
    assert t.link("text_0_p0", "continues") is None and t.link("text_1_p0", "runs_into") is None
    m = t.annotators[-1].measurements
    assert (m["paragraphs"], m["continuations"]) == (1, 1)
    # reaching the end margin without a mark: a space joins them
    t = recompose(column("text_0", ["The nest is built of dead", "grasses and bents, and the"]),
                  column("text_1", ["lining of finer stuff."], order=1, y=400))
    assert decisions(t.paragraphs[0]) == [("continuation", "end_margin", 1)]
    assert written(t) == ["The nest is built of dead grasses and bents, and the lining of finer stuff."]


def test_what_ends_the_running_text():
    """A sentence end, an indented first row, a heading or a picture between: no continuation."""
    a = ["The nest is built of dead", "grasses and bents, and the"]
    assert not recompose(column("text_0", [*a[:1], "grasses and bents."]),
                         column("text_1", ["lining"], order=1, y=400)).links
    indented = column("text_1", ["lining of finer", "stuff."], order=1, y=400, indents={0})
    assert not recompose(column("text_0", a), indented).links
    for between in (column("title_1", ["A HEADING"], order=1, y=300, label="section_header"),
                    (region("picture_1", "picture", 100, 300, 800, 50, 1), [])):
        t = recompose(column("text_0", a), between, column("text_2", ["lining of finer stuff."], order=2, y=400))
        assert not t.links


# ---------------------------------------------------------------------------------------- across pages

def item(*pages):
    return UnicodeParagraphsEngine()(list(pages), page_ids=[f"b_{k:04d}" for k in range(1, len(pages) + 1)])


def page(rows, number=None, **kw):
    parts = [column("text_0", rows, **kw)]
    if number is not None:
        parts.append((region("number_1", "page_footer", 450, 900, 40, 20, 1, raw="number"),
                      [line("number_1", 0, 450, 900, 40, 20, number)]))
    return page_with([r for r, _ in parts], [ln for _, ls in parts for ln in ls])


def test_a_page_number_between_two_pages_does_not_close_the_paragraph():
    first = page(["It was a dark and stormy night when", "the ship left the harbour and turned to"], number="12")
    second = page(["the north, where the ice waited."], number="13")
    a, b = item(first, second)
    (end, number), (start, _) = a.paragraphs, b.paragraphs
    assert [a.line(i).reading.text for r in number.rows for i in r.lines] == ["12"]
    assert a.link(number.id, "runs_into") is None and a.link(number.id, "continues") is None
    assert a.link(end.id, "runs_into") == "b_0002#text_0_p0" and b.link(start.id, "continues") == "b_0001#text_0_p0"
    assert [ln.annotator for ln in a.links + b.links] == [1, 1]           # each page's link by its own annotator
    assert (a.annotators[-1].measurements["continuations"], b.annotators[-1].measurements["continuations"]) == (0, 1)
    # a page number with a letter in it is text: it closes the paragraph
    a, b = item(page([first.lines[0].reading.text, "the ship left the harbour and turned to"], number="p. 12"),
                second)
    assert not a.links
    # each page alone: no continuation across the break
    for t in (page(["It was a dark and stormy night when", "the ship left the harbour and turned to"], number="12"),):
        (alone,) = UnicodeParagraphsEngine()([t])
        assert not alone.links


def test_a_continuation_over_three_pages_decides_on_the_whole_text():
    """The chain's text so far is what the next decision reads: the lexicon's lookup for the last word."""
    pages = [page(["The rows of the first page run", "on to the next one without a stop and the"]),
             page(["text goes on here and ends in Nord-"]),
             page(["see, where Nord-See is the other form."])]
    a, b, c = item(*pages)
    assert a.link(a.paragraphs[0].id, "runs_into") == "b_0002#text_0_p0"
    assert b.link(b.paragraphs[0].id, "runs_into") == "b_0003#text_0_p0"
    assert decisions(b.paragraphs[0]) == [("continuation", "division_mark", 0)]
    from linecaster.document.strategy import apply
    from linecaster.engines import LinkedDocumentEngine

    doc = LinkedDocumentEngine().item_document([a, b, c], "item", page_ids=["b_0001", "b_0002", "b_0003"],
                                                  sizes=[(1000, 1000)] * 3)
    (text,) = [x.text for x in apply(doc, "unicode-marks+flow").blocks]
    assert "ends in Nord-see, where" in text                          # attested: the hyphen kept, no space


# ------------------------------------------------------------------------------------------- thresholds

def test_every_recomposition_threshold_is_an_option():
    rows = ["A first paragraph runs on", "to the end of the column.", "An indented one starts here", "and ends.",
            "After a gap a third one", "runs to the end of the line", "and stops short.", "A fourth one starts flush."]
    c = column("text_0", rows, indents={2}, gaps={4}, short={6})
    count = lambda **o: len(recompose(c, **o).paragraphs)          # noqa: E731
    assert count() == 4
    assert count(indent=3.0) == 3                     # 40 px is 2 ems: not indented enough
    assert count(gap_leading=3.0) == 3                # the gap is no blank line
    assert count(gap_height=3.0) == 3
    assert count(short_row=20.0) == 3                 # 300 px is 15 ems: not short enough
    assert count(short_row_width=0.5) == 3
    assert count(justified_share=1.0) == 3            # not justified: a short row ends nothing
    assert count(justified_rows=20) == 3
    # a paragraph that reaches the end margin runs on; with a tighter margin it does not
    a, b = column("text_0", ["The nest is built of dead", "grasses and bents, and the"]), \
        column("text_1", ["lining of finer stuff."], order=1, y=400)
    assert recompose(a, b).link("text_0_p0", "runs_into") is not None
    a2 = column("text_0", ["The nest is built of dead", "grasses and bents, and the"], short={1})
    assert recompose(a2, b).link("text_0_p0", "runs_into") is None
    assert recompose(a2, b, end_margin=20.0).link("text_0_p0", "runs_into") is not None
    # convention marks
    # convention marks: what the recomposition reads as a mark at a row end (a paragraph left open); the text's
    # marks are a strategy's (unicode-marks: ¬ is one, = is not)
    marks = column("text_0", ["Die Untersuchung der Ab¬", "lagerungen ist alt; die Ab=", "lagerungen"])
    assert written(recompose(marks)) == ["Die Untersuchung der Ablagerungen ist alt; die Ab= lagerungen"]
    assert len(recompose(marks, convention_marks="¬=").paragraphs) == 1
    # right to left: the start margin is on the right
    rtl = page_with([region("text_0", "text", 100, 100, 800, 90, 0)],
                    [line("text_0", 0, 100, 100, 800, 20, "שורה ראשונה של הפסקה"),
                     line("text_0", 1, 100, 130, 760, 20, "פסקה חדשה מוזחת מימין"),
                     line("text_0", 2, 100, 160, 800, 20, "והיא ממשיכה")])
    assert len(UnicodeParagraphsEngine()([rtl.model_copy(deep=True)])[0].paragraphs) == 1
    assert len(UnicodeParagraphsEngine(rtl=True)([rtl.model_copy(deep=True)])[0].paragraphs) == 2
    with pytest.raises(ValueError):
        UnicodeParagraphsEngine(no_such=1)


# -------------------------------------------------------------------------------------------- text only

def test_text_only_transcriptions_make_one_paragraph_per_region():
    """Without geometry: a region (or a page without regions) is one paragraph up to each row without text (a
    blank line, a plain text's paragraph break), division marks by the Unicode rules and the lexicon; only a mark
    leaves it open."""
    def text_only(rows):
        t = Transcription()
        a = t.add_annotator(Annotator(kind="file", step="transcription", name="text"))
        for i, s in enumerate(rows):
            t.add_line(a, f"l{i}", text=s)
        t.add_order(a, lines=[ln.id for ln in t.lines])
        return UnicodeParagraphsEngine()([t])[0]

    t = text_only(["Die Untersuchung der Ab-", "lagerungen zeigt den Nord-", "Ostsee-Raum.", "Ein Satz."])
    (p,) = t.paragraphs
    assert p.region is None and p.id == "p0" and [r.lines for r in p.rows] == [["l0"], ["l1"], ["l2"], ["l3"]]
    assert decisions(p) == []
    assert written(t) == ["Die Untersuchung der Ablagerungen zeigt den Nord-Ostsee-Raum. Ein Satz."]
    # a blank line ends the paragraph; several, or one at the page's head or foot, are no paragraphs of their own
    t = text_only(["", "KOPF", "", "", "Die Untersuchung der Ab-", "lagerungen ist alt.", "", "Ein Absatz.", ""])
    head, first, second = t.paragraphs
    assert [p.id for p in t.paragraphs] == ["p0", "p1", "p2"]
    assert [[r.lines for r in p.rows] for p in t.paragraphs] == [[["l1"]], [["l4"], ["l5"]], [["l7"]]]
    assert decisions(head) == [] and decisions(first) == decisions(second) == [("paragraph_break", "gap", 0)]
    assert written(t) == ["KOPF", "Die Untersuchung der Ablagerungen ist alt.", "Ein Absatz."]
    assert written(t, "literal") == ["KOPF", "Die Untersuchung der Ab-\nlagerungen ist alt.", "Ein Absatz."]
    # regions without geometry in their lines: one paragraph each, continued by a division mark only
    t = Transcription()
    a = t.add_annotator(Annotator(step="layout", name="test"))
    for rid in ("r0", "r1"):
        t.add_region(a, rid, [0, 0, 10, 10], [[0, 0], [10, 0], [10, 10], [0, 10]], label="text", role="text")
    t.add_line(a, "a", region="r0", text="Die Unter-")
    t.add_line(a, "b", region="r1", text="suchung ist alt.")
    t.add_order(a, ["r0", "r1"])
    (t,) = UnicodeParagraphsEngine()([t])
    first, second = t.paragraphs
    assert t.link(first.id, "runs_into") == "r1_p0" and second.id == "r1_p0"
    assert written(t, "literal") == ["Die Unter-\nsuchung ist alt."]
    assert written(t) == ["Die Untersuchung ist alt."]


def test_removed_regions_are_left_out_and_a_later_recomposition_makes_the_paragraphs_anew():
    """A region a status puts nowhere is not there for the recomposition; a second call adds its own paragraphs (the
    page's latest), the first call's stay."""
    from linecaster.text.paragraphs import paragraphs

    a = column("text_0", ["The nest is built of dead", "grasses and bents, and the"])
    b = column("text_2", ["lining of finer stuff."], order=2, y=400)
    t = page_with([a[0], region("picture_1", "picture", 100, 300, 800, 50, 1), b[0]], a[1] + b[1])
    t.classify(0, "picture_1", "status", "removed")
    (t,) = UnicodeParagraphsEngine()([t])
    assert t.link("text_0_p0", "runs_into") == "text_2_p0"              # the picture no longer ends the text
    (t,) = UnicodeParagraphsEngine()([t])
    assert sum(r.kind == "paragraph" for r in t.ranges) == 4 and [p.annotator for p in paragraphs(t)] == [2, 2]
    assert [[r.lines for r in p.rows] for p in paragraphs(t)] == [[r.lines for r in p.rows] for p in t.paragraphs[:2]]

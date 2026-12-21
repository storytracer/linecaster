"""What linecaster prepares for a scorer, on pages written for the test: display formulas of a text-only page in
every delimiter form, formulas and elements that have nothing in the matching lane, equation numbers, tables with
empty cells, pipe tables, tags inside words and character references. Each case is one way of writing the same
content, which must score as the same content."""
from __future__ import annotations

import pytest

pytest.importorskip("rapidfuzz")

from linecaster.data.transcription import Annotator, Cell, Formula, Source, Table, Transcription  # noqa: E402
from linecaster.evaluation.elements import elements, formula_body, line_formula  # noqa: E402
from linecaster.evaluation.lanes import normalize  # noqa: E402
from linecaster.evaluation.metrics import score_elements, score_page  # noqa: E402
from linecaster.evaluation.teds import teds  # noqa: E402

LANES = ("diplomatic", "reading")
SCORERS = ("ocrd-cer-element", "omnidocbench-edit-element", "pubtabnet-teds", "pubtabnet-teds-structure", "ocrd-cer-formula", "omnidocbench-edit-order")


def truth(*blocks) -> Transcription:
    """A ground truth of regions: ("paragraph", [lines]), ("formula", latex), ("table", [[cells]]; None: no cell)."""
    t = Transcription(source=Source(kind="ground_truth"))
    a = t.add_annotator(Annotator(step="import", name="test", kind="human"))
    for k, (role, body) in enumerate(blocks):
        rid = f"r{k}"
        t.add_region(a, rid, role=role)
        if role == "formula":
            t.add_line(a, f"{rid}_l0", region=rid, text=body)
            t.formulas.append(Formula(annotator=a, target=rid, latex=body))
        elif role == "table":
            t.tables.append(table(body, rid))
            for i, row in enumerate(body):
                t.add_line(a, f"{rid}_l{i}", region=rid, text=" ".join(s for s in row if s))
        else:
            for i, s in enumerate(body):
                t.add_line(a, f"{rid}_l{i}", region=rid, text=s)
    return t


def table(rows, target: str = "") -> Table:
    cells = [Cell(start_row=i, end_row=i + 1, start_col=j, end_col=j + 1, text=s)
             for i, row in enumerate(rows) for j, s in enumerate(row) if s is not None]
    return Table(annotator=0, target=target, num_rows=len(rows), num_cols=max(len(r) for r in rows), cells=cells)


def text_only(markdown: str) -> Transcription:
    """A model's completion read as lines: no regions."""
    t = Transcription(source=Source(kind="produced"))
    a = t.add_annotator(Annotator(step="recognition", name="test"))
    for i, s in enumerate(markdown.split("\n")):
        t.add_line(a, f"l{i}", text=s)
    return t


def scored(gt: Transcription, out: Transcription) -> dict:
    got = score_elements(gt, out, texts=("full",), lanes=LANES, matching_lane="alnum", scorers=SCORERS, matching="ngram-containment")
    rows = got["rows"]

    def errors(scorer: str, lane: str | None) -> int:
        return sum(r["s"] + r["d"] + r["i"] for r in rows if r["scorer"] == scorer and r.get("lane") == lane)

    kinds = {k.removeprefix("groups_"): v for k, v in got["page"].items() if k.startswith("groups_") and v}
    return {"formula": errors("ocrd-cer-formula", None), "diplomatic": errors("ocrd-cer-element", "diplomatic"),
            "reading": errors("ocrd-cer-element", "reading"), "groups": kinds,
            "teds": [r["teds"] for r in rows if r["scorer"] == "pubtabnet-teds" and r["lane"] == "diplomatic"],
            "order": next(r["order_edits"] for r in rows if r["scorer"] == "omnidocbench-edit-order")}


PERFECT = {"formula": 0, "diplomatic": 0, "reading": 0, "order": 0}


def perfect(got: dict) -> bool:
    return {k: got[k] for k in PERFECT} == PERFECT and set(got["groups"]) == {"one"}


# ------------------------------------------------------------------------------------- display formulas
@pytest.mark.parametrize("form", ["$$E = m c^{2}$$", r"\[E = m c^{2}\]", "$E = m c^{2}$", r"\(E = m c^{2}\)",
                                  "$$\nE = m c^{2}\n$$", "\\[\nE = m c^{2}\n\\]"])
def test_a_display_formula_of_a_text_only_page_is_read_in_every_delimiter_form(form):
    gt = truth(("paragraph", ["The energy of a body at rest is"]), ("formula", r"E = m c^{2}"),
               ("paragraph", ["as was shown in 1905."]))
    out = text_only(f"The energy of a body at rest is\n\n{form}\n\nas was shown in 1905.")
    assert [e.kind for e in elements(out)] == ["text", "formula", "text"]
    assert perfect(scored(gt, out))


def test_what_fills_a_line_is_a_display_formula_and_two_prices_are_none():
    assert line_formula(["$$a=b$$"], 0) == ("a=b", 0) and line_formula([r"\[a=b\]"], 0) == ("a=b", 0)
    assert line_formula(["$a=b$"], 0) == ("a=b", 0) and line_formula([r"\(a=b\)"], 0) == ("a=b", 0)
    assert line_formula(["$$a=b$$ (1)", "next"], 0) == ("a=b", 0)             # its number after it, on its line
    assert line_formula(["$$", "a=b", "$$", "next"], 0) == ("a=b", 2)
    assert line_formula(["$5 and $6"], 0) is None                              # the closing $ follows a space
    assert line_formula(["$ a $"], 0) is None and line_formula(["$5$ and more"], 0) is None
    assert line_formula(["$$ never closed", "text"], 0) is None                # no closing delimiter: text
    page = text_only("$$a=b$$ (1)\n\nA paragraph after it.\n\n$$ never closed\n\nAnother paragraph.")
    assert [(e.kind, e.content) for e in elements(page)] == [
        ("formula", "a=b"), ("text", "A paragraph after it."), ("text", "$$ never closed"),
        ("text", "Another paragraph.")]


def test_an_equation_number_is_no_part_of_its_formula():
    assert formula_body("a^{2}+b^{2}=c^{2}\n(1)") == "a^{2}+b^{2}=c^{2}"
    assert formula_body("a=b\n(2.3a)") == "a=b" and formula_body(r"a=b \tag{2}") == "a=b"
    assert formula_body("f(1)") == "f(1)" and formula_body("a=b\n(c)") == "a=b\n(c)"      # an argument, a term
    gt = truth(("paragraph", ["By the theorem,"]), ("formula", "a^{2}+b^{2}=c^{2}"))
    for form in ("$$\na^{2}+b^{2}=c^{2}\n(1)\n$$", "$$a^{2}+b^{2}=c^{2}$$ (1)", "$$a^{2}+b^{2}=c^{2} \\tag{1}$$"):
        assert perfect(scored(gt, text_only(f"By the theorem,\n\n{form}"))), form
    numbered = truth(("paragraph", ["By the theorem,"]), ("formula", "a^{2}+b^{2}=c^{2}\n(1)"))
    assert perfect(scored(numbered, gt)) and perfect(scored(gt, numbered))    # the ground truth's number as well


def test_a_formula_of_greek_letters_and_signs_matches_itself():
    greek = r"\frac{\psi-\epsilon}{\Theta}=\eta"
    gt = truth(("paragraph", ["We then have"]), ("formula", greek), ("paragraph", ["which closes the proof."]))
    assert normalize(greek, "alnum") == "" and normalize(f"\\({greek}\\)", "alnum") == "ψ ε θ η"
    assert perfect(scored(gt, gt))
    assert perfect(scored(gt, text_only(f"We then have\n\n$${greek}$$\n\nwhich closes the proof.")))
    misread = truth(("paragraph", ["We then have"]), ("formula", greek.replace("psi", "phi")),
                    ("paragraph", ["which closes the proof."]))
    got = scored(gt, misread)
    assert got["formula"] > 0 and set(got["groups"]) == {"one"}               # matched, and its error counted


def test_a_formula_goes_through_the_lanes_as_what_it_prints():
    gt = truth(("formula", "a^{2}+b^{2}\n=c^{2}"))
    rows = score_elements(gt, gt, texts=("full",), lanes=("reading",), matching_lane="alnum",
                          scorers=("ocrd-cer-element",), matching="ngram-containment")["rows"]
    assert [r["n"] for r in rows] == [len("a2+b2=c2")]                         # the formula read, on one line


# ------------------------------------------------------------------- elements without letters or digits
def test_elements_without_letters_or_digits_match_among_themselves():
    blocks = [("paragraph", ["End of the first part."]), ("paragraph", ["* * * * *"]), ("paragraph", ["— — —"]),
              ("paragraph", ["The second part begins."])]
    gt = truth(*blocks)
    assert perfect(scored(gt, gt)) and scored(gt, gt)["groups"] == {"one": 4}
    assert perfect(scored(gt, text_only("End of the first part.\n\n* * * * *\n\n— — —\n\nThe second part begins.")))
    without = truth(blocks[0], blocks[3])
    got = scored(gt, without)                                                  # left out: missed, as it should be
    assert got["groups"] == {"one": 2, "missed": 2} and got["diplomatic"] == len("* * * * *") + len("— — —")
    other = truth(blocks[0], ("paragraph", ["· · ·"]), blocks[3])
    got = scored(gt, other)                                                    # other signs: no match by chance
    assert got["groups"].get("missed") and got["groups"].get("extra")


# ------------------------------------------------------------------------------------------------ tables
FULL = [["Port", "Ships", "Tons"], ["Hull", "12", "340"], ["Leith", "", "125"], ["Dover", "7", "98"]]
HOLE = [["Port", "Ships", "Tons"], ["Hull", "12", "340"], ["Leith", None, "125"], ["Dover", "7", "98"]]


def test_an_empty_cell_written_and_one_left_out_are_the_same_table():
    assert teds(table(FULL), table(HOLE)) == teds(table(HOLE), table(FULL)) == 1.0
    assert teds(table(FULL), table(HOLE), structure_only=True) == 1.0
    html = ("<table><tr><td>Port</td><td>Ships</td><td>Tons</td></tr><tr><td>Hull</td><td>12</td><td>340</td></tr>"
            "<tr><td>Leith</td><td></td><td>125</td></tr><tr><td>Dover</td><td>7</td><td>98</td></tr></table>")
    assert scored(truth(("table", HOLE)), text_only(html))["teds"] == [1.0]
    # a cell with text that is left out is still an error, and so is a last column left out
    lost = [["Port", "Ships", "Tons"], ["Hull", None, "340"], ["Leith", "", "125"], ["Dover", "7", "98"]]
    assert teds(table(FULL), table(lost)) < 1.0
    narrow = [row[:2] for row in FULL]
    assert teds(table(FULL), table(narrow)) < 1.0
    # a position a spanning cell covers is no empty position
    spanning = Table(annotator=0, target="", num_rows=2, num_cols=2, cells=[
        Cell(start_row=0, end_row=2, start_col=0, end_col=1, text="a"),
        Cell(start_row=0, end_row=1, start_col=1, end_col=2, text="b"),
        Cell(start_row=1, end_row=2, start_col=1, end_col=2, text="c")])
    assert teds(spanning, spanning) == 1.0 and teds(spanning, table([["a", "b"], ["a", "c"]])) < 1.0


def test_a_pipe_table_keeps_an_escaped_bar_in_its_cell_and_decodes_character_references():
    rows = [["Sign", "Meaning"], ["a|b", "a or b"], ["R&D", "research"]]
    gt = truth(("table", rows))
    pipe = "| Sign | Meaning |\n|---|---|\n| a\\|b | a or b |\n| R&amp;D | research |"
    found = next(e for e in elements(text_only(pipe)) if e.kind == "table")
    assert [(c.start_row, c.start_col, c.text) for c in found.table.cells] == [
        (0, 0, "Sign"), (0, 1, "Meaning"), (1, 0, "a|b"), (1, 1, "a or b"), (2, 0, "R&D"), (2, 1, "research")]
    got = scored(gt, text_only(pipe))
    assert got["teds"] == [1.0] and got["diplomatic"] == 0
    html = ("<table><tr><td>Sign</td><td>Meaning</td></tr><tr><td>a|b</td><td>a or b</td></tr>"
            "<tr><td>R&amp;D</td><td>research</td></tr></table>")
    assert scored(gt, text_only(html))["teds"] == [1.0]                         # as the same table in HTML


def test_a_table_s_cells_are_compared_with_their_whitespace_collapsed_in_the_page_s_text_too():
    spanned = Table(annotator=0, target="r0", num_rows=2, num_cols=2, cells=[
        Cell(start_row=0, end_row=1, start_col=0, end_col=2, text="Ships  of the line "),
        Cell(start_row=1, end_row=2, start_col=0, end_col=1, text="Hull"),
        Cell(start_row=1, end_row=2, start_col=1, end_col=2, text=" 12")])
    def page(tb):
        t = truth(("paragraph", ["A list."]))
        t.add_region(0, "r9", role="table")
        t.tables.append(tb.model_copy(update={"target": "r9"}))
        t.add_line(0, "r9_l0", region="r9", text="Ships of the line Hull 12")
        return t
    tidy = spanned.model_copy(update={"cells": [c.model_copy(update={"text": " ".join(c.text.split())})
                                                for c in spanned.cells]})
    rows = score_page(page(tidy), page(spanned), texts=("full",), lanes=("diplomatic",), scorers=("ocrd-cer",))["rows"]
    assert [(r["s"], r["d"], r["i"]) for r in rows] == [(0, 0, 0)]


# ------------------------------------------------------------------------------- tags and references
def words(gt: Transcription, out: Transcription, lane: str) -> tuple[int, int, int, int]:
    rows = score_page(gt, out, texts=("full",), lanes=(lane,), scorers=("ocrd-cer", "ocrd-bag-of-words"))["rows"]
    c = next(r for r in rows if r["scorer"] == "ocrd-cer")
    b = next(r for r in rows if r["scorer"] == "ocrd-bag-of-words")
    return c["s"] + c["d"] + c["i"], b["words_true"], b["words_output"], b["words_both"]


def test_a_tag_inside_a_word_does_not_break_the_word_in_a_lane_that_removes_markup():
    gt = truth(("paragraph", ["A plate of 185mm by 2cm, H2O and x2."]))
    tagged = text_only("A plate of 185<sup>mm</sup> by 2<sup>cm</sup>, H<sub>2</sub>O and <i>x</i><sup>2</sup>.")
    assert words(gt, tagged, "reading") == (0, 9, 9, 9)
    assert normalize("185<sup>mm</sup>", "reading") == "185mm" == normalize("185<SUP>mm</SUP>", "alnum")
    assert normalize("one<br>two</p><p>three<td>four</td>", "reading") == "one two three four"   # these divide
    errors, _, output, both = words(gt, tagged, "diplomatic")                  # as written: the tags are text
    assert errors > 0 and output > 9 and both < 9


def test_a_character_reference_is_its_character_in_a_lane_that_removes_markup():
    gt = truth(("paragraph", ["Smith & Sons, Law & Order, été"]))
    written = text_only("Smith &amp; Sons, Law &amp; Order, &eacute;t&#233;")
    assert words(gt, written, "reading") == (0, 5, 5, 5)
    assert normalize("&#xE9;t&eacute; &lt;3", "reading") == "été <3"
    # a reference needs its semicolon and a known name: nothing else is taken for one
    assert normalize("AT&T, R&D &regards &nosuch; &copy", "reading") == "at&t, r&d &regards &nosuch; &copy"
    assert words(gt, written, "diplomatic")[0] > 0                             # as written: the reference is text

"""OTSL tables (``linecaster.formats.otsl``): the grid with spans and headers, as a region reader stores a model's
answer (the shape of real completions, with text written for the test)."""
from __future__ import annotations

from linecaster.formats.otsl import grid, is_otsl, table_from_otsl

#: three columns of names, two cells of the last rows empty at the start (as a model wrote a list of authorities)
LIST = ("<otsl><fcel>As one by—<fcel>As another by—<fcel>As a third by—<nl><fcel>A. Able.1<fcel>B. Baker.6"
        "<fcel>C. Clark.13<nl><ecel><fcel>D. Dodd.11<fcel>E. Eve.18<nl></otsl>")


def test_cells_rows_and_empty_cells():
    tb = table_from_otsl(LIST, annotator=0, target="r1")
    assert (tb.num_rows, tb.num_cols, tb.target) == (3, 3, "r1")
    text = {(c.start_row, c.start_col): c.text for c in tb.cells}
    assert text[(0, 1)] == "As another by—" and text[(1, 2)] == "C. Clark.13" and text[(2, 0)] == ""
    assert all(c.row_span == c.col_span == 1 for c in tb.cells)


def test_spans_and_headers():
    s = ("<otsl><ched>Year<ched>Place<lcel><nl><rhed>1901<fcel>North<fcel>South<nl><ucel><fcel>East<fcel>West<nl>"
         "<srow>Totals<lcel><lcel><nl></otsl>")
    tb = table_from_otsl(s, annotator=0, target="")
    cells = {(c.start_row, c.start_col): c for c in tb.cells}
    assert (cells[(0, 1)].col_span, cells[(0, 1)].column_header) == (2, True)
    assert (cells[(1, 0)].row_span, cells[(1, 0)].row_header, cells[(1, 0)].text) == (2, True, "1901")
    assert (cells[(3, 0)].col_span, cells[(3, 0)].row_section) == (3, True)
    assert (2, 0) not in cells and (0, 2) not in cells          # covered by the spans


def test_whitespace_and_what_is_no_table():
    assert grid("<fcel> a \n b <fcel>c<nl>") == [[("fcel", "a b"), ("fcel", "c")]]
    assert is_otsl(LIST) and not is_otsl("<table><tr><td>a</td></tr></table>") and not is_otsl("<fcel>a")
    assert table_from_otsl("<lcel><nl>", annotator=0, target="") is None
